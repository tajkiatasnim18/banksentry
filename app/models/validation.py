from __future__ import annotations

from typing import Any

from app.models.errors import (
    INVALID_FIELD,
    MISSING_FIELD,
    UNKNOWN_ACCOUNT,
    UNKNOWN_TYPE,
)
from app.utils.timeutil import parse_date, parse_timestamp


EVENT_TYPES = {
    "ANALYST_VERDICT",
    "BENEFICIARY_ADD",
    "BILL_PAY",
    "CARD_TXN",
    "DEVICE_CHANGE",
    "LOGIN",
    "MFS_CASHOUT",
    "PASSWORD_RESET",
    "REMITTANCE_IN",
    "RULES_UPDATE",
    "SALARY_CREDIT",
    "SESSION_END",
    "SESSION_START",
    "SIM_SWAP",
    "TRANSFER",
}

SEGMENTS = {"STUDENT", "SALARIED", "BUSINESS", "ELDERLY", "EXPAT_FAMILY", "GENERAL"}
AGE_BANDS = {"18-25", "26-35", "36-45", "46-59", "60+"}
RAILS = {"NPSB", "BEFTN", "RTGS", "INTERNAL"}
ENTRY_MODES = {"ONLINE", "POS"}
VERDICTS = {"FRAUD", "LEGIT"}


def _required(obj: dict[str, Any], key: str) -> Any:
    if key not in obj or obj[key] is None:
        raise MISSING_FIELD
    return obj[key]


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _enum(value: object, choices: set[str]) -> None:
    if not isinstance(value, str) or value not in choices:
        raise INVALID_FIELD


def _string(value: object) -> None:
    if not isinstance(value, str):
        raise INVALID_FIELD


def _timestamp(value: object) -> None:
    try:
        parse_timestamp(value)
    except Exception as exc:
        raise INVALID_FIELD from exc


def _date(value: object) -> None:
    try:
        parse_date(value)
    except Exception as exc:
        raise INVALID_FIELD from exc


def _customer(value: object) -> None:
    if not isinstance(value, dict):
        raise INVALID_FIELD
    _string(_required(value, "id"))
    _enum(_required(value, "segment"), SEGMENTS)
    _enum(_required(value, "age_band"), AGE_BANDS)
    for key in ("account_age_days", "last_active_days", "avg_monthly_out"):
        number = _required(value, key)
        if not _is_int(number) or number < 0:
            raise INVALID_FIELD
    _string(_required(value, "home_geo"))


def _counterparty(value: object) -> None:
    if not isinstance(value, dict):
        raise INVALID_FIELD
    _string(_required(value, "account_id"))
    _string(_required(value, "bank"))
    _string(_required(value, "name"))
    if "first_seen" not in value:
        raise MISSING_FIELD
    first_seen = value["first_seen"]
    if first_seen is not None:
        _date(first_seen)


def _beneficiary(value: object) -> None:
    if not isinstance(value, dict):
        raise INVALID_FIELD
    for key in ("account_id", "bank", "name"):
        _string(_required(value, key))


def _merchant(value: object) -> None:
    if not isinstance(value, dict):
        raise INVALID_FIELD
    for key in ("id", "category", "country"):
        _string(_required(value, key))


def _config(value: object) -> None:
    if not isinstance(value, dict):
        raise INVALID_FIELD
    for key in ("night_start", "night_end"):
        _timestamp(_required(value, key))
    for key in ("hold_capacity_per_hour", "gap_timeout_ms"):
        number = _required(value, key)
        if not _is_int(number) or number < 0:
            raise INVALID_FIELD
    accounts = _required(value, "accounts")
    if not isinstance(accounts, list):
        raise INVALID_FIELD
    seen: set[str] = set()
    for account in accounts:
        if not isinstance(account, dict):
            raise INVALID_FIELD
        account_id = _required(account, "account_id")
        customer_id = _required(account, "customer_id")
        balance = _required(account, "balance")
        _string(account_id)
        _string(customer_id)
        if not _is_int(balance) or balance < 0:
            raise INVALID_FIELD
        if account_id in seen:
            raise INVALID_FIELD
        seen.add(account_id)
    rules = _required(value, "rules")
    if not isinstance(rules, dict):
        raise INVALID_FIELD


def validate_event(payload: dict[str, Any]) -> dict[str, Any]:
    session_id = _required(payload, "session_id")
    _string(session_id)
    seq = _required(payload, "seq")
    if not _is_int(seq) or seq <= 0:
        raise INVALID_FIELD
    event_type = _required(payload, "type")
    if not isinstance(event_type, str):
        raise INVALID_FIELD
    if event_type not in EVENT_TYPES:
        raise UNKNOWN_TYPE
    _timestamp(_required(payload, "ts"))
    _timestamp(_required(payload, "received_at"))

    if event_type == "SESSION_START":
        if seq != 1:
            raise INVALID_FIELD
        _config(_required(payload, "config"))
        return payload
    if event_type == "SESSION_END":
        return payload
    if event_type == "RULES_UPDATE":
        if not isinstance(_required(payload, "rules"), dict):
            raise INVALID_FIELD
        return payload
    if event_type == "ANALYST_VERDICT":
        ref_seq = _required(payload, "ref_seq")
        if not _is_int(ref_seq) or ref_seq <= 0:
            raise INVALID_FIELD
        _enum(_required(payload, "verdict"), VERDICTS)
        return payload

    if event_type in {
        "BENEFICIARY_ADD",
        "BILL_PAY",
        "CARD_TXN",
        "DEVICE_CHANGE",
        "LOGIN",
        "MFS_CASHOUT",
        "PASSWORD_RESET",
        "REMITTANCE_IN",
        "SALARY_CREDIT",
        "SIM_SWAP",
        "TRANSFER",
    }:
        _customer(_required(payload, "customer"))

    if event_type == "BENEFICIARY_ADD":
        _beneficiary(_required(payload, "beneficiary"))
    elif event_type == "BILL_PAY":
        _string(_required(payload, "account_id"))
        amount = _required(payload, "amount")
        if not _is_int(amount) or amount <= 0:
            raise INVALID_FIELD
        _string(_required(payload, "biller_category"))
    elif event_type == "CARD_TXN":
        _string(_required(payload, "account_id"))
        amount = _required(payload, "amount")
        if not _is_int(amount) or amount <= 0:
            raise INVALID_FIELD
        _string(_required(payload, "card_id"))
        _merchant(_required(payload, "merchant"))
        _enum(_required(payload, "entry_mode"), ENTRY_MODES)
    elif event_type == "DEVICE_CHANGE":
        _string(_required(payload, "old_device_id"))
        _string(_required(payload, "new_device_id"))
    elif event_type == "LOGIN":
        _string(_required(payload, "device_id"))
        _string(_required(payload, "geo"))
        success = _required(payload, "success")
        if not isinstance(success, bool):
            raise INVALID_FIELD
    elif event_type == "MFS_CASHOUT":
        _string(_required(payload, "account_id"))
        amount = _required(payload, "amount")
        if not _is_int(amount) or amount <= 0:
            raise INVALID_FIELD
        _string(_required(payload, "agent_id"))
        _string(_required(payload, "geo"))
        if "memo" in payload and payload["memo"] is not None:
            _string(payload["memo"])
    elif event_type == "PASSWORD_RESET":
        _string(_required(payload, "device_id"))
        _string(_required(payload, "method"))
    elif event_type == "REMITTANCE_IN":
        _string(_required(payload, "account_id"))
        amount = _required(payload, "amount")
        if not _is_int(amount) or amount <= 0:
            raise INVALID_FIELD
        _string(_required(payload, "source_country"))
    elif event_type == "SALARY_CREDIT":
        _string(_required(payload, "account_id"))
        amount = _required(payload, "amount")
        if not _is_int(amount) or amount <= 0:
            raise INVALID_FIELD
        _string(_required(payload, "source"))
    elif event_type == "TRANSFER":
        _string(_required(payload, "account_id"))
        amount = _required(payload, "amount")
        if not _is_int(amount) or amount <= 0:
            raise INVALID_FIELD
        _enum(_required(payload, "rail"), RAILS)
        _string(_required(payload, "device_id"))
        _string(_required(payload, "geo"))
        _counterparty(_required(payload, "counterparty"))
        if "memo" in payload and payload["memo"] is not None:
            _string(payload["memo"])
    return payload


def validate_account(payload: dict[str, Any], accounts: set[str]) -> None:
    event_type = payload["type"]
    if event_type in {
        "BILL_PAY",
        "CARD_TXN",
        "MFS_CASHOUT",
        "REMITTANCE_IN",
        "SALARY_CREDIT",
        "TRANSFER",
    }:
        if payload["account_id"] not in accounts:
            raise UNKNOWN_ACCOUNT
    if event_type == "TRANSFER" and payload["rail"] == "INTERNAL":
        if payload["counterparty"]["account_id"] not in accounts:
            raise UNKNOWN_ACCOUNT
