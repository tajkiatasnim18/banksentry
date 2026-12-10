from __future__ import annotations

from typing import Any

from app.engine.compiler import CompilationError, compile_ruleset
from app.engine.evaluator import explanation, resolve_rules
from app.engine.facts import MISSING, facts_for_event, get_path
from app.services.ledger import Ledger
from app.storage.memory import SessionState
from app.utils.timeutil import dhaka_hour, parse_timestamp


MONEY_OUT = {"TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY"}
MONEY_IN = {"SALARY_CREDIT", "REMITTANCE_IN"}


def _ack() -> dict[str, Any]:
    return {
        "decision": "ACK",
        "reason_codes": ["NONE"],
        "matched_rules": [],
        "actions": [],
    }


def _rule_fact_values(
    event: dict[str, Any],
    rules: dict[str, Any],
    state: SessionState,
    balance_before: int | None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    fact_names: set[str] = set()

    def collect(condition: Any) -> None:
        if not isinstance(condition, dict):
            return
        if "fact" in condition:
            fact_names.add(condition["fact"])
        for key in ("all", "any"):
            for child in condition.get(key, []):
                collect(child)
        if "not" in condition:
            collect(condition["not"])

    for rule in rules["rules"]:
        if rule["enabled"]:
            collect(rule["when"])
    facts = facts_for_event(event, state, rules, balance_before)
    values = dict(facts)
    for name in fact_names:
        if name.startswith("event."):
            value = get_path(event, name[len("event.") :])
            values[name] = MISSING if value is MISSING else value
        elif name not in values:
            values[name] = MISSING
    return facts, values


def _money_response(
    decision: str,
    reasons: list[str],
    matched: list[str],
    actions: list[dict[str, str]],
    balance_after: int,
    facts: dict[str, Any] | None,
    explanation_text: str,
) -> dict[str, Any]:
    response: dict[str, Any] = {
        "decision": decision,
        "reason_codes": reasons,
        "matched_rules": matched,
        "actions": actions,
        "balance_after": balance_after,
    }
    if facts is not None:
        response["facts"] = facts
    response["explanation"] = explanation_text
    return response


def process_event(
    state: SessionState,
    event: dict[str, Any],
) -> tuple[int, dict[str, Any]]:
    event_type = event["type"]
    if event_type == "SESSION_START":
        config = event["config"]
        state.config = config
        state.accounts = {
            account["account_id"]: {
                "balance": account["balance"],
                "reserved": 0,
            }
            for account in config["accounts"]
        }
        try:
            state.rules = compile_ruleset(config["rules"])
            state.default = config["rules"]["default"]
        except (CompilationError, KeyError, TypeError, ValueError):
            state.rules = {
                "default": config["rules"]["default"],
                "rules": [],
            }
            state.default = config["rules"]["default"]
            return 422, {"error": "COMPILATION_FAILED"}
        return 200, _ack()

    if event_type == "RULES_UPDATE":
        try:
            compiled = compile_ruleset(event["rules"])
        except (CompilationError, KeyError, TypeError, ValueError):
            return 422, {"error": "COMPILATION_FAILED"}
        state.rules = compiled
        return 200, _ack()

    if event_type == "ANALYST_VERDICT":
        ref_seq = event["ref_seq"]
        hold = state.holds.get(ref_seq)
        ref_event = state.events.get(ref_seq)
        if (
            event["verdict"] == "FRAUD"
            and ref_event is not None
            and ref_event["type"] == "TRANSFER"
        ):
            state.confirmed_fraud.add(
                ref_event["counterparty"]["account_id"]
            )
        if hold is not None and hold["open"]:
            ledger = Ledger(state)
            if event["verdict"] == "FRAUD":
                ledger.release(hold["account_id"], hold["amount"])
            else:
                ledger.capture(hold["account_id"], hold["amount"])
                if (
                    hold["event"]["type"] == "TRANSFER"
                    and hold["event"]["rail"] == "INTERNAL"
                ):
                    ledger.credit(
                        hold["event"]["counterparty"]["account_id"],
                        hold["amount"],
                    )
            hold["open"] = False
        return 200, _ack()

    if event_type not in MONEY_IN and event_type not in MONEY_OUT:
        state.history.append(event)
        return 200, _ack()

    ledger = Ledger(state)
    account_id = event["account_id"]
    amount = event["amount"]
    balance_before = ledger.available(account_id)

    if event_type in MONEY_IN:
        ledger.credit(account_id, amount)
        response = _money_response(
            "APPROVE",
            ["NONE"],
            [],
            [],
            ledger.available(account_id),
            None,
            "Money credited.",
        )
        state.history.append(event)
        return 200, response

    if ledger.is_frozen(account_id):
        response = _money_response(
            "DECLINE",
            ["ACCOUNT_FROZEN"],
            [],
            [],
            balance_before,
            None,
            "Account is frozen.",
        )
        state.history.append(event)
        return 200, response

    if balance_before < amount:
        response = _money_response(
            "DECLINE",
            ["INSUFFICIENT_FUNDS"],
            [],
            [],
            balance_before,
            None,
            "Insufficient available funds.",
        )
        state.history.append(event)
        return 200, response

    rules = state.rules
    if rules is None:
        rules = {"default": {"decision": "APPROVE", "reason": "NONE"}, "rules": []}
    facts, values = _rule_fact_values(event, rules, state, balance_before)
    decision, reasons, matched, _, freeze = resolve_rules(rules, values)
    actions: list[dict[str, str]] = []

    if decision == "HOLD":
        hour = dhaka_hour(parse_timestamp(event["ts"]))
        used = state.hold_counts.get(hour, 0)
        capacity = state.config["hold_capacity_per_hour"] if state.config else 0
        if used >= capacity:
            decision = "APPROVE"
            reasons = ["HOLD_CAPACITY_EXCEEDED"]
            freeze = False
        else:
            state.hold_counts[hour] = used + 1

    if decision == "DECLINE" and freeze:
        actions = [{"type": "FREEZE", "account_id": account_id}]
        ledger.freeze(account_id)

    if decision == "APPROVE":
        ledger.debit(account_id, amount)
        if event_type == "TRANSFER" and event["rail"] == "INTERNAL":
            ledger.credit(event["counterparty"]["account_id"], amount)
    elif decision == "HOLD":
        ledger.reserve(account_id, amount)
        state.holds[event["seq"]] = {
            "open": True,
            "account_id": account_id,
            "amount": amount,
            "event": event,
        }
        # Holds are keyed by the event's seq, which is supplied by session orchestration.

    response = _money_response(
        decision,
        reasons,
        matched,
        actions,
        ledger.available(account_id),
        facts,
        explanation(decision, matched, reasons, facts),
    )
    state.history.append(event)
    return 200, response
