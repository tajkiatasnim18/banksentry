from __future__ import annotations

from app.engine.compiler import compile_rule
from app.engine.evaluator import evaluate_condition, resolve_rules
from app.engine.facts import compute_feature


def test_compiler_r1_and_r2_texts() -> None:
    r1 = {
        "id": "R-ATO-02",
        "priority": 10,
        "enabled": True,
        "text": "If the customer's SIM was swapped 60 minutes ago or less, and it's a transfer to a payee they have never paid before, and on top of both of those either the amount is 50000 Taka or more or the account has already sent 1 or more outgoing payments (transfers, MFS cash-outs, card payments or bill payments) in the 10 minutes before this one, then decline it as an account takeover, freeze the account, and don't check any further rules.",
    }
    compiled = compile_rule(r1)
    assert compiled["when"] == {
        "all": [
            {"fact": "f.mins_since_sim_swap", "op": "lte", "value": 60},
            {"fact": "counterparty.is_new", "op": "eq", "value": True},
            {
                "any": [
                    {"fact": "event.amount", "op": "gte", "value": 50000},
                    {"fact": "f.out_count_10m", "op": "gte", "value": 1},
                ]
            },
        ]
    }
    assert compiled["then"] == {
        "decision": "DECLINE",
        "reason": "ACCOUNT_TAKEOVER",
        "freeze": True,
    }
    assert compiled["stop"] is True


def test_compiler_preserves_open_text_case_and_typed_number() -> None:
    rule = {
        "id": "R-1",
        "priority": 1,
        "enabled": True,
        "text": 'If the memo is "Cash", approve it with no fraud reason, and keep checking the rest.',
    }
    assert compile_rule(rule)["when"] == {
        "fact": "event.memo",
        "op": "eq",
        "value": "Cash",
    }
    typed = {
        "id": "R-2",
        "priority": 2,
        "enabled": True,
        "text": "If the amount is the number 1, decline it with no fraud reason, and keep checking the rest.",
    }
    assert compile_rule(typed)["when"]["value"] == 1


def test_operator_type_and_missing_semantics() -> None:
    assert not evaluate_condition(
        {"fact": "x", "op": "neq", "value": 1}, {"x": True}
    )
    assert evaluate_condition(
        {"not": {"fact": "x", "op": "neq", "value": 1}}, {"x": True}
    )
    assert evaluate_condition(
        {"fact": "x", "op": "not_in", "value": []}, {"x": 1}
    )
    assert evaluate_condition(
        {"fact": "x", "op": "contains_any", "value": [""]}, {"x": "abc"}
    )
    assert not evaluate_condition(
        {"fact": "x", "op": "contains_any", "value": []}, {"x": "abc"}
    )


def test_multiple_matched_rules_severity_and_deduplication() -> None:
    rules = {
        "default": {"decision": "APPROVE", "reason": "NONE"},
        "rules": [
            {
                "id": "R-1",
                "priority": 10,
                "enabled": True,
                "when": {"all": []},
                "then": {
                    "decision": "HOLD",
                    "reason": "ACCOUNT_TAKEOVER",
                    "freeze": False,
                },
                "stop": False,
            },
            {
                "id": "R-2",
                "priority": 20,
                "enabled": True,
                "when": {"all": []},
                "then": {
                    "decision": "DECLINE",
                    "reason": "ACCOUNT_TAKEOVER",
                    "freeze": True,
                },
                "stop": False,
            },
        ],
    }
    decision, reasons, matched, _, freeze = resolve_rules(rules, {})
    assert decision == "DECLINE"
    assert reasons == ["ACCOUNT_TAKEOVER"]
    assert matched == ["R-1", "R-2"]
    assert freeze is True


def test_feature_window_boundary_inclusivity() -> None:
    current = {
        "type": "TRANSFER",
        "ts": "2026-12-10T22:30:00+06:00",
        "account_id": "A-1",
        "amount": 100,
    }
    history = [
        {
            "type": "TRANSFER",
            "ts": "2026-12-10T22:20:00+06:00",
            "account_id": "A-1",
            "amount": 50,
        }
    ]
    assert compute_feature("f.out_count_10m", current, history) == 1
    history[0]["ts"] = "2026-12-10T21:59:59+06:00"
    assert compute_feature("f.out_count_10m", current, history) == 0
    assert compute_feature("f.out_sum_30m_inc", current, history) == 100


def test_feature_minutes_are_whole_minutes() -> None:
    current = {
        "type": "TRANSFER",
        "ts": "2026-12-10T22:30:59+06:00",
        "customer": {"id": "C-1"},
    }
    history = [
        {
            "type": "SIM_SWAP",
            "ts": "2026-12-10T22:15:00+06:00",
            "customer": {"id": "C-1"},
        }
    ]
    assert compute_feature("f.mins_since_sim_swap", current, history) == 15
