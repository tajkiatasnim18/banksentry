from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app
from app.services.session import SessionStore
from app.storage.memory import MemoryStore


def _customer() -> dict[str, object]:
    return {
        "id": "C-1",
        "segment": "SALARIED",
        "age_band": "26-35",
        "account_age_days": 100,
        "last_active_days": 1,
        "avg_monthly_out": 1000,
        "home_geo": "Dhaka",
    }


def _rules(text: str) -> dict[str, object]:
    return {
        "version": "R",
        "default": {"decision": "APPROVE", "reason": "NONE"},
        "rules": [{"id": "R-1", "priority": 1, "enabled": True, "text": text}],
    }


def _start(
    *,
    rules: dict[str, object] | None = None,
    accounts: list[dict[str, object]] | None = None,
    capacity: int = 5,
) -> dict[str, object]:
    return {
        "session_id": "S-1",
        "seq": 1,
        "type": "SESSION_START",
        "ts": "2026-12-10T22:30:00+06:00",
        "received_at": "2026-12-10T22:30:00+06:00",
        "config": {
            "night_start": "2026-12-10T22:30:00+06:00",
            "night_end": "2026-12-11T04:00:00+06:00",
            "hold_capacity_per_hour": capacity,
            "gap_timeout_ms": 1500,
            "accounts": accounts
            or [{"account_id": "A-1", "customer_id": "C-1", "balance": 1000}],
            "rules": rules
            or {
                "version": "R-0",
                "default": {"decision": "APPROVE", "reason": "NONE"},
                "rules": [],
            },
        },
    }


def _transfer(
    seq: int,
    *,
    account_id: str = "A-1",
    amount: int = 100,
    rail: str = "NPSB",
    cp: str = "X-1",
) -> dict[str, object]:
    return {
        "session_id": "S-1",
        "seq": seq,
        "type": "TRANSFER",
        "ts": f"2026-12-10T22:30:{seq:02d}+06:00",
        "received_at": "2026-12-10T22:30:00+06:00",
        "customer": _customer(),
        "account_id": account_id,
        "amount": amount,
        "rail": rail,
        "device_id": "D-1",
        "geo": "Dhaka",
        "counterparty": {
            "account_id": cp,
            "bank": "Other",
            "name": "Payee",
            "first_seen": None,
        },
    }


def _verdict(seq: int, ref_seq: int, verdict: str) -> dict[str, object]:
    return {
        "session_id": "S-1",
        "seq": seq,
        "type": "ANALYST_VERDICT",
        "ts": f"2026-12-10T22:30:{seq:02d}+06:00",
        "received_at": "2026-12-10T22:30:00+06:00",
        "ref_seq": ref_seq,
        "verdict": verdict,
    }


def test_hold_capacity_and_fraud_release() -> None:
    app.state.store = SessionStore(MemoryStore())
    hold_rule = _rules(
        "If the amount is 1 Taka or more, hold it for the analysts as an account takeover, and keep checking the rest."
    )

    with TestClient(app) as client:
        client.post("/decide", json=_start(rules=hold_rule, capacity=1))
        held = client.post("/decide", json=_transfer(2))
        assert held.json()["decision"] == "HOLD"
        assert held.json()["balance_after"] == 900
        client.post("/decide", json=_verdict(3, 2, "FRAUD"))
        exceeded = client.post("/decide", json=_transfer(4))
        assert exceeded.json()["decision"] == "APPROVE"
        assert exceeded.json()["reason_codes"] == ["HOLD_CAPACITY_EXCEEDED"]
        assert exceeded.json()["balance_after"] == 900
        state = app.state.store.memory._sessions["S-1"]
        assert "X-1" in state.confirmed_fraud


def test_internal_hold_legit_capture_and_credit() -> None:
    app.state.store = SessionStore(MemoryStore())
    accounts = [
        {"account_id": "A-1", "customer_id": "C-1", "balance": 1000},
        {"account_id": "A-2", "customer_id": "C-2", "balance": 0},
    ]
    hold_rule = _rules(
        "If the amount is 1 Taka or more, hold it for the analysts as an account takeover, and keep checking the rest."
    )

    with TestClient(app) as client:
        client.post("/decide", json=_start(rules=hold_rule, accounts=accounts))
        held = client.post(
            "/decide",
            json=_transfer(2, account_id="A-1", rail="INTERNAL", cp="A-2"),
        )
        assert held.json()["decision"] == "HOLD"
        assert held.json()["balance_after"] == 900
        client.post("/decide", json=_verdict(3, 2, "LEGIT"))
        state = app.state.store.memory._sessions["S-1"]
        assert state.accounts["A-1"]["balance"] == 900
        assert state.accounts["A-2"]["balance"] == 100


def test_freeze_and_money_in_while_frozen() -> None:
    app.state.store = SessionStore(MemoryStore())
    freeze_rule = _rules(
        "If the amount is 1 Taka or more, decline it as an account takeover and freeze the account, and don't check any further rules."
    )

    with TestClient(app) as client:
        client.post("/decide", json=_start(rules=freeze_rule))
        first = client.post("/decide", json=_transfer(2))
        assert first.json()["actions"] == [
            {"type": "FREEZE", "account_id": "A-1"}
        ]
        second = client.post("/decide", json=_transfer(3))
        assert second.json()["decision"] == "DECLINE"
        assert second.json()["reason_codes"] == ["ACCOUNT_FROZEN"]
        credit = {
            "session_id": "S-1",
            "seq": 4,
            "type": "SALARY_CREDIT",
            "ts": "2026-12-10T22:30:04+06:00",
            "received_at": "2026-12-10T22:30:04+06:00",
            "customer": _customer(),
            "account_id": "A-1",
            "amount": 100,
            "source": "Employer",
        }
        credited = client.post("/decide", json=credit)
        assert credited.json()["decision"] == "APPROVE"
        assert credited.json()["balance_after"] == 1100
