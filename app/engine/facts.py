from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from app.storage.memory import SessionState
from app.utils.timeutil import (
    calendar_days_between,
    dhaka_hour,
    parse_date,
    parse_timestamp,
    timestamp_in_window,
    whole_minutes_between,
)


MISSING = object()


def get_path(obj: Any, path: str) -> Any:
    value = obj
    for part in path.split("."):
        if not isinstance(value, dict) or part not in value or value[part] is None:
            return MISSING
        value = value[part]
    return value


def typed_key(value: Any) -> tuple[str, Any]:
    return (type(value).__name__, value)


@dataclass(frozen=True)
class FeatureSpec:
    event_types: frozenset[str]
    key: str
    window: int | None
    current: bool
    aggregate: str
    default: Any = 0
    value_field: str | None = None
    predicate: Callable[[dict[str, Any]], bool] | None = None


def _success_false(event: dict[str, Any]) -> bool:
    return event.get("success") is False


def _success_true(event: dict[str, Any]) -> bool:
    return event.get("success") is True


def _amount_ge_10000(event: dict[str, Any]) -> bool:
    amount = event.get("amount")
    return isinstance(amount, int) and not isinstance(amount, bool) and amount >= 10000


def _amount_le_100(event: dict[str, Any]) -> bool:
    amount = event.get("amount")
    return isinstance(amount, int) and not isinstance(amount, bool) and amount <= 100


def _first_seen_missing(event: dict[str, Any]) -> bool:
    cp = event.get("counterparty")
    return not isinstance(cp, dict) or cp.get("first_seen") is None


OUT_TYPES = frozenset({"TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY"})


FEATURE_SPECS: dict[str, FeatureSpec] = {
    "f.agents_90m": FeatureSpec(
        frozenset({"MFS_CASHOUT"}), "account_id", 90, True, "distinct",
        value_field="agent_id",
    ),
    "f.bills_20m": FeatureSpec(
        frozenset({"BILL_PAY"}), "account_id", 20, False, "count"
    ),
    "f.card_30m": FeatureSpec(
        frozenset({"CARD_TXN"}), "card_id", 30, False, "count"
    ),
    "f.card_cnt_5m": FeatureSpec(
        frozenset({"CARD_TXN"}), "card_id", 5, False, "count"
    ),
    "f.card_count_10m": FeatureSpec(
        frozenset({"CARD_TXN"}), "card_id", 10, False, "count"
    ),
    "f.card_max_120m": FeatureSpec(
        frozenset({"CARD_TXN"}), "card_id", 120, True, "max",
        default=MISSING, value_field="amount",
    ),
    "f.card_max_30m": FeatureSpec(
        frozenset({"CARD_TXN"}), "card_id", 30, False, "max",
        default=MISSING, value_field="amount",
    ),
    "f.card_txn_15m": FeatureSpec(
        frozenset({"CARD_TXN"}), "card_id", 15, False, "count"
    ),
    "f.cash_count_60m": FeatureSpec(
        frozenset({"MFS_CASHOUT"}), "customer.id", 60, False, "count"
    ),
    "f.cash_max_45m": FeatureSpec(
        frozenset({"MFS_CASHOUT"}), "account_id", 45, False, "max",
        default=MISSING, value_field="amount",
    ),
    "f.cashouts_10m": FeatureSpec(
        frozenset({"MFS_CASHOUT"}), "account_id", 10, False, "count"
    ),
    "f.cp_senders_30m": FeatureSpec(
        frozenset({"TRANSFER"}), "counterparty.account_id", 30, True,
        "distinct", value_field="account_id",
    ),
    "f.cust_amt_60m": FeatureSpec(
        frozenset({"TRANSFER", "LOGIN"}), "customer.id", 60, False, "sum",
        value_field="amount",
    ),
    "f.dev_big_60m": FeatureSpec(
        frozenset({"TRANSFER", "MFS_CASHOUT"}), "device_id", 60, False,
        "count", predicate=_amount_ge_10000,
    ),
    "f.dev_fail_30m": FeatureSpec(
        frozenset({"LOGIN"}), "device_id", 30, False, "count",
        predicate=_success_false,
    ),
    "f.dev_people_60m": FeatureSpec(
        frozenset({"LOGIN", "TRANSFER"}), "device_id", 60, False,
        "distinct", value_field="customer.id",
    ),
    "f.devices_60m": FeatureSpec(
        frozenset({"LOGIN"}), "customer.id", 60, False, "distinct",
        value_field="device_id",
    ),
    "f.failed_25m": FeatureSpec(
        frozenset({"LOGIN"}), "customer.id", 25, False, "count",
        predicate=_success_false,
    ),
    "f.last_memo": FeatureSpec(
        frozenset({"TRANSFER"}), "account_id", None, False, "latest",
        default=MISSING, value_field="memo",
    ),
    "f.last_out_memo": FeatureSpec(
        frozenset({"TRANSFER", "MFS_CASHOUT"}), "account_id", None, False,
        "latest", default=MISSING, value_field="memo",
    ),
    "f.last_reset_method": FeatureSpec(
        frozenset({"PASSWORD_RESET"}), "customer.id", None, False,
        "latest", default=MISSING, value_field="method",
    ),
    "f.mins_since_device_change": FeatureSpec(
        frozenset({"DEVICE_CHANGE"}), "customer.id", None, False, "mins",
        default=MISSING,
    ),
    "f.mins_since_fail": FeatureSpec(
        frozenset({"LOGIN"}), "customer.id", None, False, "mins",
        default=MISSING, predicate=_success_false,
    ),
    "f.mins_since_login": FeatureSpec(
        frozenset({"LOGIN"}), "customer.id", None, False, "mins",
        default=MISSING, predicate=_success_true,
    ),
    "f.mins_since_out": FeatureSpec(
        OUT_TYPES, "account_id", None, False, "mins", default=MISSING,
    ),
    "f.mins_since_reset": FeatureSpec(
        frozenset({"PASSWORD_RESET"}), "customer.id", None, False, "mins",
        default=MISSING,
    ),
    "f.mins_since_sim_swap": FeatureSpec(
        frozenset({"SIM_SWAP"}), "customer.id", None, False, "mins",
        default=MISSING,
    ),
    "f.new_device": FeatureSpec(
        frozenset({"DEVICE_CHANGE"}), "customer.id", None, False, "latest",
        default=MISSING, value_field="new_device_id",
    ),
    "f.out_cnt_60m": FeatureSpec(
        OUT_TYPES, "account_id", 60, False, "count"
    ),
    "f.out_new_sum_90m": FeatureSpec(
        frozenset({"TRANSFER"}), "account_id", 90, False, "sum",
        value_field="amount", predicate=_first_seen_missing,
    ),
    "f.out_sum_30m_inc": FeatureSpec(
        OUT_TYPES, "account_id", 30, True, "sum", value_field="amount"
    ),
    "f.payers_60m": FeatureSpec(
        frozenset({"TRANSFER"}), "counterparty.account_id", 60, False,
        "distinct", value_field="account_id",
    ),
    "f.senders_15m": FeatureSpec(
        frozenset({"TRANSFER"}), "counterparty.account_id", 15, True,
        "distinct", value_field="account_id",
    ),
    "f.senders_to_cp_60m": FeatureSpec(
        frozenset({"TRANSFER"}), "counterparty.account_id", 60, True,
        "distinct", value_field="account_id",
    ),
    "f.small_card_10m": FeatureSpec(
        frozenset({"CARD_TXN"}), "card_id", 10, False, "count",
        predicate=_amount_le_100,
    ),
    "f.tr_max_60m": FeatureSpec(
        frozenset({"TRANSFER"}), "account_id", 60, False, "max",
        default=MISSING, value_field="amount",
    ),
}

for window in (10, 15, 20, 25, 30):
    FEATURE_SPECS[f"f.out_count_{window}m"] = FeatureSpec(
        OUT_TYPES, "account_id", window, False, "count"
    )
for window in (20, 30, 45, 60):
    FEATURE_SPECS[f"f.failed_logins_{window}m"] = FeatureSpec(
        frozenset({"LOGIN"}), "customer.id", window, False, "count",
        predicate=_success_false,
    )
for window in (15, 30, 60, 90):
    FEATURE_SPECS[f"f.out_sum_{window}m"] = FeatureSpec(
        OUT_TYPES, "account_id", window, False, "sum", value_field="amount"
    )


def _matches(event: dict[str, Any], spec: FeatureSpec) -> bool:
    if event.get("type") not in spec.event_types:
        return False
    if spec.predicate is not None and not spec.predicate(event):
        return False
    return True


def compute_feature(
    name: str,
    event: dict[str, Any],
    history: list[dict[str, Any]],
) -> Any:
    if name not in FEATURE_SPECS:
        return MISSING
    spec = FEATURE_SPECS[name]
    current_key = get_path(event, spec.key)
    if current_key is MISSING:
        return MISSING
    candidates = list(history)
    if spec.current:
        candidates.append(event)
    now = parse_timestamp(event["ts"])
    matching: list[dict[str, Any]] = []
    for candidate in candidates:
        if not _matches(candidate, spec):
            continue
        candidate_key = get_path(candidate, spec.key)
        if candidate_key is MISSING or typed_key(candidate_key) != typed_key(current_key):
            continue
        if spec.window is not None:
            candidate_ts = parse_timestamp(candidate["ts"])
            if not timestamp_in_window(candidate_ts, now, spec.window):
                continue
        matching.append(candidate)

    if spec.aggregate == "count":
        return len(matching)
    if spec.aggregate == "sum":
        total = 0
        for candidate in matching:
            value = candidate.get(spec.value_field or "")
            if isinstance(value, int) and not isinstance(value, bool):
                total += value
        return total
    if spec.aggregate == "max":
        max_values: list[int] = []
        for candidate in matching:
            value = candidate.get(spec.value_field or "")
            if isinstance(value, int) and not isinstance(value, bool):
                max_values.append(value)
        return max(max_values) if max_values else MISSING
    if spec.aggregate == "distinct":
        distinct_values: set[tuple[str, Any]] = set()
        for candidate in matching:
            value = get_path(candidate, spec.value_field or "")
            if value is not MISSING:
                distinct_values.add(typed_key(value))
        return len(distinct_values)
    if spec.aggregate == "latest":
        if not matching:
            return MISSING
        value = get_path(matching[-1], spec.value_field or "")
        return MISSING if value is MISSING else value
    if spec.aggregate == "mins":
        if not matching:
            return MISSING
        return whole_minutes_between(
            parse_timestamp(matching[-1]["ts"]), now
        )
    return spec.default


def compute_builtin(
    name: str,
    event: dict[str, Any],
    state: SessionState,
    balance_before: int | None,
) -> Any:
    if name == "account.balance":
        return balance_before
    if name == "txn.hour":
        return dhaka_hour(parse_timestamp(event["ts"]))
    if name == "txn.geo_is_home":
        geo = event.get("geo")
        customer = event.get("customer")
        if geo is None or not isinstance(customer, dict):
            return MISSING
        return geo == customer.get("home_geo")
    if name == "txn.amount_pct_of_monthly_avg":
        amount = event.get("amount")
        customer = event.get("customer")
        if not isinstance(amount, int) or isinstance(amount, bool):
            return MISSING
        avg = customer.get("avg_monthly_out") if isinstance(customer, dict) else None
        if not isinstance(avg, int) or isinstance(avg, bool):
            return MISSING
        return amount * 100 // max(1, avg)
    if name == "counterparty.is_new":
        cp = event.get("counterparty")
        return cp.get("first_seen") is None if isinstance(cp, dict) else MISSING
    if name == "counterparty.first_seen_days":
        cp = event.get("counterparty")
        if not isinstance(cp, dict) or cp.get("first_seen") is None:
            return MISSING
        try:
            return calendar_days_between(
                parse_date(cp["first_seen"]), parse_timestamp(event["ts"])
            )
        except Exception:
            return MISSING
    if name == "counterparty.confirmed_fraud":
        cp = event.get("counterparty")
        if not isinstance(cp, dict):
            return MISSING
        return cp.get("account_id") in state.confirmed_fraud
    if name == "counterparty.mins_since_beneficiary_add":
        cp = event.get("counterparty")
        if not isinstance(cp, dict):
            return MISSING
        account_id = cp.get("account_id")
        for prior in reversed(state.history):
            if prior.get("type") != "BENEFICIARY_ADD":
                continue
            beneficiary = prior.get("beneficiary")
            customer = prior.get("customer")
            if (
                isinstance(beneficiary, dict)
                and beneficiary.get("account_id") == account_id
                and isinstance(customer, dict)
                and customer.get("id") == event.get("customer", {}).get("id")
            ):
                return whole_minutes_between(
                    parse_timestamp(prior["ts"]), parse_timestamp(event["ts"])
                )
        return MISSING
    return MISSING


def fact_names(condition: Any) -> set[str]:
    names: set[str] = set()
    if not isinstance(condition, dict):
        return names
    if "fact" in condition:
        names.add(condition["fact"])
    for key in ("all", "any"):
        if key in condition:
            for child in condition[key]:
                names.update(fact_names(child))
    if "not" in condition:
        names.update(fact_names(condition["not"]))
    return names


def ordered_fact_names(condition: Any) -> list[str]:
    names: list[str] = []

    def visit(node: Any) -> None:
        if not isinstance(node, dict):
            return
        if "fact" in node and node["fact"] not in names:
            names.append(node["fact"])
        for key in ("all", "any"):
            for child in node.get(key, []):
                visit(child)
        if "not" in node:
            visit(node["not"])

    visit(condition)
    return names


def facts_for_event(
    event: dict[str, Any],
    state: SessionState,
    rules: dict[str, Any] | None,
    balance_before: int | None,
) -> dict[str, Any]:
    if rules is None:
        return {}
    names: list[str] = []
    for rule in rules["rules"]:
        if rule["enabled"]:
            for name in ordered_fact_names(rule["when"]):
                if name not in names:
                    names.append(name)
    output: dict[str, Any] = {}
    for name in names:
        if name.startswith("event."):
            continue
        if name.startswith("f."):
            value = compute_feature(name, event, state.history)
        else:
            value = compute_builtin(name, event, state, balance_before)
        output[name] = None if value is MISSING else value
    return output
