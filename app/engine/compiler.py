from __future__ import annotations

import json
import re
from typing import Any


class CompilationError(Exception):
    pass


FACT_ALIASES = [
    ("customer's latest SIM swap", "f.mins_since_sim_swap"),
    ("their latest SIM swap", "f.mins_since_sim_swap"),
    ("the customer's latest SIM swap", "f.mins_since_sim_swap"),
    ("customer's SIM was swapped", "f.mins_since_sim_swap"),
    ("customer's SIM", "f.mins_since_sim_swap"),
    ("latest SIM swap", "f.mins_since_sim_swap"),
    ("their SIM", "f.mins_since_sim_swap"),
    ("failed to log in", "f.failed_logins_45m"),
    ("failed logins", "f.failed_logins_45m"),
    ("failed login", "f.failed_logins_45m"),
    ("outgoing payments", "f.out_count_10m"),
    ("outgoing payment", "f.out_count_10m"),
    ("account already made", "f.out_count_10m"),
    ("account has already sent", "f.out_count_10m"),
    ("payee they have never paid before", "counterparty.is_new"),
    ("payee this customer has never paid before", "counterparty.is_new"),
    ("payee has never paid before", "counterparty.is_new"),
    ("never paid before", "counterparty.is_new"),
    ("new payee", "counterparty.is_new"),
    ("amount", "event.amount"),
    ("account balance", "account.balance"),
    ("hour", "txn.hour"),
    ("time of day", "txn.hour"),
    ("geo is home", "txn.geo_is_home"),
    ("usual location", "txn.geo_is_home"),
    ("percentage of monthly average", "txn.amount_pct_of_monthly_avg"),
    ("payee is new", "counterparty.is_new"),
    ("days since first paid", "counterparty.first_seen_days"),
    ("confirmed fraud", "counterparty.confirmed_fraud"),
    ("minutes since beneficiary add", "counterparty.mins_since_beneficiary_add"),
    ("customer segment", "event.customer.segment"),
    ("customer age band", "event.customer.age_band"),
    ("account age", "event.customer.account_age_days"),
    ("days since last active", "event.customer.last_active_days"),
    ("monthly outgoing average", "event.customer.avg_monthly_out"),
    ("customer's usual location", "event.customer.home_geo"),
    ("customer's location", "event.customer.home_geo"),
    ("transaction location", "event.geo"),
    ("device", "event.device_id"),
    ("rail", "event.rail"),
    ("memo", "event.memo"),
    ("payee account", "event.counterparty.account_id"),
    ("payee bank", "event.counterparty.bank"),
    ("payee name", "event.counterparty.name"),
    ("first seen", "event.counterparty.first_seen"),
    ("agent", "event.agent_id"),
    ("card", "event.card_id"),
    ("merchant category", "event.merchant.category"),
    ("merchant country", "event.merchant.country"),
    ("entry mode", "event.entry_mode"),
    ("biller category", "event.biller_category"),
    ("salary source", "event.source"),
    ("source country", "event.source_country"),
    ("login success", "event.success"),
    ("old device", "event.old_device_id"),
    ("new device", "event.new_device_id"),
    ("reset method", "event.method"),
    ("beneficiary account", "event.beneficiary.account_id"),
    ("verdict", "event.verdict"),
]


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip()).lower()


def _parse_typed_value(text: str) -> Any:
    text = text.strip()
    lower = text.lower()
    if lower.startswith("the number "):
        raw = text[len("the number ") :]
        if re.fullmatch(r"-?\d+", raw):
            return int(raw)
    if lower.startswith("the string "):
        raw = text[len("the string ") :]
        if raw.startswith('"') and raw.endswith('"'):
            return json.loads(raw)
    if lower == "true":
        return True
    if lower == "false":
        return False
    if lower == "null":
        return None
    if re.fullmatch(r"-?\d+", text):
        return int(text)
    if text.startswith('"') and text.endswith('"'):
        return json.loads(text)
    enum = {
        "npsb": "NPSB",
        "beftn": "BEFTN",
        "rtgs": "RTGS",
        "internal": "INTERNAL",
        "sent by npsb": "NPSB",
        "sent by beftn": "BEFTN",
        "sent by rtgs": "RTGS",
        "sent by internal": "INTERNAL",
        "student": "STUDENT",
        "student customers": "STUDENT",
        "salaried": "SALARIED",
        "salaried customers": "SALARIED",
        "business": "BUSINESS",
        "business customers": "BUSINESS",
        "elderly": "ELDERLY",
        "elderly customers": "ELDERLY",
        "expat family": "EXPAT_FAMILY",
        "expat family customers": "EXPAT_FAMILY",
        "general": "GENERAL",
        "general customers": "GENERAL",
        "18 to 25": "18-25",
        "26 to 35": "26-35",
        "36 to 45": "36-45",
        "46 to 59": "46-59",
        "aged 60 or more": "60+",
        "60 plus": "60+",
        "online": "ONLINE",
        "used online": "ONLINE",
        "pos": "POS",
        "used at a pos": "POS",
        "fraud": "FRAUD",
        "legit": "LEGIT",
    }
    if lower in enum:
        return enum[lower]
    return text


def _parse_list(text: str) -> list[Any]:
    text = text.strip()
    if "empty list" in text:
        return []
    parts = re.split(r"\s*,\s*|\s+and\s+", text)
    return [_parse_typed_value(part.strip()) for part in parts if part.strip()]


def _find_fact(text: str) -> tuple[str, str]:
    normalized = _normalize(text)
    window_match = re.search(r"(\d+)\s+minutes", normalized)
    window = int(window_match.group(1)) if window_match else None

    if "failed to log in" in normalized or "failed logins" in normalized:
        if window == 25:
            return "f.failed_25m", normalized
        if window in {20, 30, 45, 60}:
            return f"f.failed_logins_{window}m", normalized

    if "outgoing payment" in normalized:
        if "sum" in normalized:
            if "current event also counts" in normalized:
                return "f.out_sum_30m_inc", normalized
            if window in {15, 30, 60, 90}:
                return f"f.out_sum_{window}m", normalized
        if "first_seen" in normalized or "first seen" in normalized:
            return "f.out_new_sum_90m", normalized
        if window == 60:
            return "f.out_cnt_60m", normalized
        if window in {10, 15, 20, 25, 30}:
            return f"f.out_count_{window}m", normalized
    if "sum of event.amount" in normalized and "earlier transfers" in normalized:
        if "first_seen" in normalized or "first seen" in normalized:
            return "f.out_new_sum_90m", normalized
        if "current event also counts" in normalized:
            return "f.out_sum_30m_inc", normalized
        if window in {15, 30, 60, 90}:
            return f"f.out_sum_{window}m", normalized

    if "number of earlier bill payments" in normalized:
        return "f.bills_20m", normalized
    if "number of earlier card payments" in normalized and "at most 100" in normalized:
        return "f.small_card_10m", normalized
    if "number of earlier card payments" in normalized:
        if window == 5:
            return "f.card_cnt_5m", normalized
        if window == 10:
            return "f.card_count_10m", normalized
        if window == 15:
            return "f.card_txn_15m", normalized
        if window == 30:
            return "f.card_30m", normalized
    if "largest event.amount" in normalized and "card" in normalized:
        if "current event also counts" in normalized:
            return "f.card_max_120m", normalized
        return "f.card_max_30m", normalized
    if "largest event.amount" in normalized and "mfs cash-outs" in normalized:
        return "f.cash_max_45m", normalized
    if "number of earlier mfs cash-outs" in normalized:
        if "same customer" in normalized:
            return "f.cash_count_60m", normalized
        if "same account" in normalized:
            if "largest" in normalized:
                return "f.cash_max_45m", normalized
            return "f.cashouts_10m", normalized
    if "number of different values" in normalized:
        if "event.agent_id" in normalized:
            return "f.agents_90m", normalized
        if "event.account_id" in normalized and "payee" in normalized:
            if "current event also counts" in normalized:
                if window == 15:
                    return "f.senders_15m", normalized
                if window == 30:
                    return "f.cp_senders_30m", normalized
                return "f.senders_to_cp_60m", normalized
            return "f.payers_60m", normalized
        if "event.customer.id" in normalized and "device" in normalized:
            return "f.dev_people_60m", normalized
        if "event.device_id" in normalized and "customer" in normalized:
            return "f.devices_60m", normalized
    if "sum of event.amount" in normalized and "transfers or logins" in normalized:
        return "f.cust_amt_60m", normalized
    if "number of earlier transfers or mfs cash-outs" in normalized:
        return "f.dev_big_60m", normalized
    if "number of earlier logins" in normalized and "same device" in normalized:
        return "f.dev_fail_30m", normalized
    if "number of earlier logins" in normalized and "same customer" in normalized:
        if window == 25:
            return "f.failed_25m", normalized
        if window in {20, 30, 45, 60}:
            return f"f.failed_logins_{window}m", normalized
    if "latest earlier event" in normalized:
        if "transfers or mfs cash-outs" in normalized:
            return "f.last_out_memo", normalized
        if "transfers" in normalized:
            return "f.last_memo", normalized
        if "password resets" in normalized:
            return "f.last_reset_method", normalized
    if "whole minutes" in normalized:
        if "device changes" in normalized:
            return "f.mins_since_device_change", normalized
        if "logins" in normalized and "success equals false" in normalized:
            return "f.mins_since_fail", normalized
        if "logins" in normalized and "success equals true" in normalized:
            return "f.mins_since_login", normalized
        if "outgoing" in normalized:
            return "f.mins_since_out", normalized
        if "password resets" in normalized:
            return "f.mins_since_reset", normalized
        if "sim swaps" in normalized:
            return "f.mins_since_sim_swap", normalized
    if "latest earlier event among the device changes" in normalized:
        return "f.new_device", normalized
    if "number of earlier card payments" in normalized and "at most 100" in normalized:
        return "f.small_card_10m", normalized
    if "largest event.amount" in normalized and "earlier transfers" in normalized:
        return "f.tr_max_60m", normalized

    failed_window = re.search(
        r"failed to log in.*?(\d+)\s+minutes", normalized
    )
    if failed_window:
        window = int(failed_window.group(1))
        if window in {20, 30, 45, 60}:
            return f"f.failed_logins_{window}m", normalized
    out_window = re.search(
        r"(?:outgoing payments?|outgoing payment).*?(\d+)\s+minutes", normalized
    )
    if out_window:
        window = int(out_window.group(1))
        if window in {10, 15, 20, 25, 30}:
            return f"f.out_count_{window}m", normalized
    for alias, fact in sorted(FACT_ALIASES, key=lambda item: len(item[0]), reverse=True):
        if alias.lower() in normalized:
            return fact, normalized
    # A table-unknown phrase is deliberately compiled to a missing fact.
    return "unknown." + re.sub(r"[^a-z0-9]+", "_", normalized).strip("_"), normalized


def _parse_leaf(text: str) -> dict[str, Any]:
    fact, normalized = _find_fact(text)
    if "is missing or null" in normalized:
        return {"fact": fact, "op": "is_missing"}
    if "is not equal to" in normalized or "is something other than" in normalized:
        match = re.search(
            r"(?:is not equal to|is something other than)\s+(.+)$",
            text,
            flags=re.I,
        )
        if not match:
            raise CompilationError
        return {"fact": fact, "op": "neq", "value": _parse_typed_value(match.group(1))}
    if "is none of" in normalized:
        match = re.search(
            r"is none of(?: these)?(?:\:)?\s*(.+)$", text, flags=re.I
        )
        if not match:
            raise CompilationError
        return {"fact": fact, "op": "not_in", "value": _parse_list(match.group(1))}
    if "is one of" in normalized:
        match = re.search(
            r"is one of(?: these)?(?:\:)?\s*(.+)$", text, flags=re.I
        )
        if not match:
            raise CompilationError
        return {"fact": fact, "op": "in", "value": _parse_list(match.group(1))}
    if "contains any of these, ignoring case" in normalized:
        match = re.search(
            r"contains any of these, ignoring case\s*:?\s*(.+)$",
            text,
            flags=re.I,
        )
        if not match:
            raise CompilationError
        return {
            "fact": fact,
            "op": "contains_any",
            "value": _parse_list(match.group(1)),
        }
    boundary = [
        (r"(\d+)(?:\s+taka)?\s+(?:minutes?\s+ago\s+)?or more", "gte"),
        (r"at least\s+(\d+)", "gte"),
        (r"(\d+)(?:\s+taka)?\s+(?:minutes?\s+ago\s+)?or less", "lte"),
        (r"no more than\s+(\d+)", "lte"),
        (r"more than\s+(\d+)", "gt"),
        (r"less than\s+(\d+)", "lt"),
    ]
    for pattern, op in boundary:
        match = re.search(pattern, normalized)
        if match:
            return {"fact": fact, "op": op, "value": int(match.group(1))}
    if "never paid before" in normalized or "is new" in normalized:
        return {"fact": fact, "op": "eq", "value": True}
    eq_patterns = [
        r"(?:is equal to|equals|is)\s+(.+)$",
        r"(?:the number|the string)\s+(.+)$",
    ]
    for pattern in eq_patterns:
        match = re.search(pattern, text, flags=re.I)
        if match:
            return {"fact": fact, "op": "eq", "value": _parse_typed_value(match.group(1))}
    if "is false" in normalized:
        return {"fact": fact, "op": "eq", "value": False}
    if "is true" in normalized:
        return {"fact": fact, "op": "eq", "value": True}
    raise CompilationError


def _split_conditions(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text.strip())
    text = re.sub(r"^(?:all of these|any one of these|three things)(?: come together)?\s*:?\s*", "", text, flags=re.I)
    text = re.sub(r"^on top of both of those\s*", "", text, flags=re.I)
    parts: list[str] = []
    start = 0
    depth = 0
    quoted = False
    index = 0
    while index < len(text):
        char = text[index]
        if char == '"':
            quoted = not quoted
        elif not quoted:
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
            elif depth == 0:
                comma_match = re.match(r",\s*(?:and\s+)?", text[index:], flags=re.I)
                and_match = re.match(r"\s+and\s+", text[index:], flags=re.I)
                match = comma_match or and_match
                if match:
                    parts.append(text[start:index].strip())
                    index += match.end()
                    start = index
                    continue
        index += 1
    parts.append(text[start:].strip())
    return [part for part in parts if part]


def parse_condition(text: str) -> dict[str, Any]:
    normalized = re.sub(r"\s+", " ", text.strip())
    lower = normalized.lower()
    if lower.startswith("it is not the case that"):
        return {
            "not": parse_condition(normalized[len("it is not the case that ") :])
        }
    if "all of an empty list of conditions" in lower:
        return {"all": []}
    if "any one of an empty list" in lower or "any of an empty list" in lower:
        return {"any": []}
    if lower.startswith("both "):
        rest = normalized[5:]
        match = re.split(r"\s+and\s+", rest, maxsplit=1, flags=re.I)
        if len(match) == 2:
            return {"all": [parse_condition(match[0]), parse_condition(match[1])]}
    if lower.startswith("either "):
        rest = normalized[7:]
        match = re.split(
            r"\s+or\s+(?=(?:the|this|a)\s)",
            rest,
            maxsplit=1,
            flags=re.I,
        )
        if len(match) == 2:
            return {"any": [parse_condition(match[0]), parse_condition(match[1])]}
    if lower.startswith("all of these"):
        rest = re.sub(r"^all of these\s*:?\s*", "", normalized, flags=re.I)
        return {"all": [parse_condition(part) for part in _split_conditions(rest)]}
    if lower.startswith("any one of these"):
        rest = re.sub(r"^any one of these\s*:?\s*", "", normalized, flags=re.I)
        return {"any": [parse_condition(part) for part in _split_conditions(rest)]}
    if lower.startswith("three things"):
        rest = re.sub(r"^three things(?: come together)?\s*:?\s*", "", normalized, flags=re.I)
        return {"all": [parse_condition(part) for part in _split_conditions(rest)]}
    if lower.startswith("on top of both of those"):
        rest = normalized[len("on top of both of those ") :]
        if rest.lower().startswith("either "):
            return parse_condition(rest)
    if ", and " in lower or " and " in lower:
        parts = _split_conditions(normalized)
        if len(parts) > 1:
            return {"all": [parse_condition(part) for part in parts]}
    if ", or " in lower or " or " in lower:
        parts = re.split(
            r"\s*,\s*or\s+(?=(?:the|this|a)\s)|"
            r"\s+or\s+(?=(?:the|this|a)\s)",
            normalized,
            maxsplit=1,
            flags=re.I,
        )
        if len(parts) == 2:
            return {"any": [parse_condition(parts[0]), parse_condition(parts[1])]}
    return _parse_leaf(normalized)


def _extract_condition(text: str) -> str:
    lower = text.lower()
    if lower.startswith("if "):
        rest = text[3:]
        match = re.search(r",\s*(?:then\s+)?(?:approve|hold|decline)\b", rest, flags=re.I)
        if match:
            return rest[: match.start()].strip()
        match = re.search(r"\s+(?:approve|hold|decline)\b", rest, flags=re.I)
        if match:
            return rest[: match.start()].strip()
    match = re.search(r"\bwhen\s+(.+)$", text, flags=re.I)
    if match:
        condition = match.group(1)
        condition = re.sub(r"\s+(?:once|after)\s+that.*$", "", condition, flags=re.I)
        condition = re.sub(r"\.\s*$", "", condition)
        return condition
    raise CompilationError


def _extract_outcome(text: str) -> tuple[str, str, bool, bool]:
    lower = text.lower()
    decision_match = re.search(r"\b(approve|hold|decline)\b", lower)
    if not decision_match:
        raise CompilationError
    decision = decision_match.group(1).upper()
    reason = "NONE"
    reasons = {
        "account takeover": "ACCOUNT_TAKEOVER",
        "mule activity": "MULE_ACTIVITY",
        "social engineering scam": "SOCIAL_ENGINEERING_SCAM",
        "card testing": "CARD_TESTING",
        "dormant reactivation": "DORMANT_REACTIVATION",
    }
    for phrase, code in reasons.items():
        if phrase in lower:
            reason = code
            break
    freeze = "freeze the account" in lower
    stop = "don't check any further rules" in lower
    if "keep checking the rest" in lower:
        stop = False
    if "don't check" not in lower and "keep checking" not in lower:
        raise CompilationError
    return decision, reason, freeze, stop


def compile_rule(rule: dict[str, Any]) -> dict[str, Any]:
    text = rule["text"]
    decision, reason, freeze, stop = _extract_outcome(text)
    condition = parse_condition(_extract_condition(text))
    return {
        "id": rule["id"],
        "priority": rule["priority"],
        "enabled": rule["enabled"],
        "when": condition,
        "then": {"decision": decision, "reason": reason, "freeze": freeze},
        "stop": stop,
    }


def compile_ruleset(ruleset: dict[str, Any]) -> dict[str, Any]:
    compiled: list[dict[str, Any]] = []
    for rule in ruleset["rules"]:
        if not rule["enabled"]:
            compiled.append(
                {
                    "id": rule["id"],
                    "priority": rule["priority"],
                    "enabled": False,
                    "when": {"all": []},
                    "then": {
                        "decision": "APPROVE",
                        "reason": "NONE",
                        "freeze": False,
                    },
                    "stop": False,
                }
            )
        else:
            compiled.append(compile_rule(rule))
    return {
        "version": ruleset["version"],
        "default": ruleset["default"],
        "rules": compiled,
    }
