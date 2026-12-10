from __future__ import annotations

import unicodedata
from typing import Any

from app.engine.facts import MISSING


def json_type(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return "other"


def _same_json_value(fact: Any, value: Any) -> bool:
    return json_type(fact) == json_type(value) and fact == value


def _leaf(condition: dict[str, Any], fact: Any) -> bool:
    op = condition["op"]
    value = condition.get("value")
    if op == "is_missing":
        return fact is MISSING or fact is None
    if fact is MISSING or fact is None:
        return False
    if op == "eq":
        return _same_json_value(fact, value)
    if op == "neq":
        if json_type(fact) != json_type(value):
            return False
        return fact != value
    if op in {"gt", "gte", "lt", "lte"}:
        if (
            not isinstance(fact, int)
            or isinstance(fact, bool)
            or not isinstance(value, int)
            or isinstance(value, bool)
        ):
            return False
        return {
            "gt": fact > value,
            "gte": fact >= value,
            "lt": fact < value,
            "lte": fact <= value,
        }[op]
    if op in {"in", "not_in"}:
        if not isinstance(value, list):
            return False
        equals = any(_same_json_value(fact, item) for item in value)
        return equals if op == "in" else not equals
    if op == "contains_any":
        if not isinstance(fact, str) or not isinstance(value, list):
            return False
        normalized_fact = unicodedata.normalize("NFC", fact).lower()
        for item in value:
            if not isinstance(item, str):
                continue
            normalized_item = unicodedata.normalize("NFC", item).lower()
            if normalized_item in normalized_fact:
                return True
        return False
    return False


def evaluate_condition(condition: dict[str, Any], fact_values: dict[str, Any]) -> bool:
    if "fact" in condition:
        fact = fact_values.get(condition["fact"], MISSING)
        return _leaf(condition, fact)
    if "all" in condition:
        return all(evaluate_condition(child, fact_values) for child in condition["all"])
    if "any" in condition:
        return any(evaluate_condition(child, fact_values) for child in condition["any"])
    if "not" in condition:
        return not evaluate_condition(condition["not"], fact_values)
    return False


def resolve_rules(
    rules: dict[str, Any],
    fact_values: dict[str, Any],
) -> tuple[str, list[str], list[str], list[dict[str, str]], bool]:
    matched: list[dict[str, Any]] = []
    for rule in sorted(
        (r for r in rules["rules"] if r["enabled"]),
        key=lambda r: (r["priority"], r["id"]),
    ):
        if evaluate_condition(rule["when"], fact_values):
            matched.append(rule)
            if rule["stop"]:
                break

    if not matched:
        default = rules["default"]
        return default["decision"], [default["reason"]], [], [], False

    severity = {"APPROVE": 0, "HOLD": 1, "DECLINE": 2}
    final_decision = max(
        (rule["then"]["decision"] for rule in matched),
        key=lambda decision: severity[decision],
    )
    reasons: list[str] = []
    for rule in matched:
        reason = rule["then"]["reason"]
        if reason not in reasons:
            reasons.append(reason)
    matched_ids = [rule["id"] for rule in matched]
    freeze = any(
        rule["then"]["decision"] == "DECLINE" and rule["then"]["freeze"]
        for rule in matched
    )
    return final_decision, reasons, matched_ids, [], freeze


def explanation(
    decision: str,
    matched_ids: list[str],
    reasons: list[str],
    facts: dict[str, Any],
) -> str:
    def format_value(value: Any) -> str:
        if value is True:
            return "true"
        if value is False:
            return "false"
        if value is None:
            return "null"
        return str(value)

    facts_text = ", ".join(
        f"{key}={format_value(value)}" for key, value in facts.items()
    )
    if not matched_ids:
        return f"{decision} by default; facts: {facts_text}."
    return (
        f"{decision} by {', '.join(matched_ids)} "
        f"({', '.join(reasons)}); facts: "
        + facts_text
        + "."
    )
