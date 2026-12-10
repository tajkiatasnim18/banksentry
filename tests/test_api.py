from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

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


def _start(
    session_id: str = "S-1",
    *,
    gap_timeout_ms: int = 1500,
    hold_capacity: int = 5,
    rules: dict[str, object] | None = None,
) -> dict[str, object]:
    return {
        "session_id": session_id,
        "seq": 1,
        "type": "SESSION_START",
        "ts": "2026-12-10T22:30:00+06:00",
        "received_at": "2026-12-10T22:30:00+06:00",
        "config": {
            "night_start": "2026-12-10T22:30:00+06:00",
            "night_end": "2026-12-11T04:00:00+06:00",
            "hold_capacity_per_hour": hold_capacity,
            "gap_timeout_ms": gap_timeout_ms,
            "accounts": [
                {"account_id": "A-1", "customer_id": "C-1", "balance": 1000}
            ],
            "rules": rules
            or {
                "version": "R-0",
                "default": {"decision": "APPROVE", "reason": "NONE"},
                "rules": [],
            },
        },
    }


def _transfer(seq: int, *, amount: int = 100, ts: str | None = None) -> dict[str, object]:
    return {
        "session_id": "S-1",
        "seq": seq,
        "type": "TRANSFER",
        "ts": ts or f"2026-12-10T22:30:{seq:02d}+06:00",
        "received_at": "2026-12-10T22:30:00+06:00",
        "customer": _customer(),
        "account_id": "A-1",
        "amount": amount,
        "rail": "NPSB",
        "device_id": "D-1",
        "geo": "Dhaka",
        "counterparty": {
            "account_id": "X-1",
            "bank": "Other",
            "name": "Payee",
            "first_seen": None,
        },
    }


def test_health_and_manual_json_errors() -> None:
    app.state.store = SessionStore(MemoryStore())
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok"}
        malformed = client.post(
            "/decide", content=b"{", headers={"content-type": "application/json"}
        )
        assert malformed.status_code == 400
        assert malformed.json() == {"error": "MALFORMED_JSON"}
        array = client.post("/decide", json=[1, 2])
        assert array.status_code == 400
        assert array.json() == {"error": "MALFORMED_JSON"}


def test_validation_idempotency_and_payload_mismatch() -> None:
    app.state.store = SessionStore(MemoryStore())
    with TestClient(app) as client:
        assert client.post("/decide", json=_start()).status_code == 200
        transfer = _transfer(2)
        first = client.post("/decide", json=transfer)
        assert first.status_code == 200
        duplicate = client.post("/decide", json=transfer)
        assert duplicate.json() == first.json()
        mismatch = dict(transfer)
        mismatch["amount"] = 101
        response = client.post("/decide", json=mismatch)
        assert response.status_code == 409
        assert response.json() == {"error": "PAYLOAD_MISMATCH"}


def test_gap_timeout_and_late_stale_seq() -> None:
    app.state.store = SessionStore(MemoryStore())
    with TestClient(app) as client:
        client.post("/decide", json=_start(gap_timeout_ms=50))
        end = {
            "session_id": "S-1",
            "seq": 4,
            "type": "SESSION_END",
            "ts": "2026-12-10T22:30:04+06:00",
            "received_at": "2026-12-10T22:30:04+06:00",
        }
        response = client.post("/decide", json=end)
        assert response.status_code == 200
        late = {
            "session_id": "S-1",
            "seq": 3,
            "type": "LOGIN",
            "ts": "2026-12-10T22:30:03+06:00",
            "received_at": "2026-12-10T22:30:03+06:00",
            "customer": _customer(),
            "device_id": "D-1",
            "geo": "Dhaka",
            "success": False,
        }
        stale = client.post("/decide", json=late)
        assert stale.status_code == 409
        assert stale.json() == {"error": "STALE_SEQ"}


def test_concurrent_withdrawals_never_overdraw() -> None:
    app.state.store = SessionStore(MemoryStore())
    with TestClient(app) as client:
        client.post("/decide", json=_start())
        with ThreadPoolExecutor(max_workers=30) as pool:
            responses = list(
                pool.map(
                    lambda seq: client.post(
                        "/decide", json=_transfer(seq, amount=100)
                    ),
                    range(2, 32),
                )
            )
        assert all(response.status_code == 200 for response in responses)
        approved = [
            response.json()
            for response in responses
            if response.json()["decision"] == "APPROVE"
        ]
        declined = [
            response.json()
            for response in responses
            if response.json()["decision"] == "DECLINE"
        ]
        assert len(approved) == 10
        assert len(declined) == 20
        assert approved[-1]["balance_after"] == 0
        assert declined[-1]["balance_after"] == 0
