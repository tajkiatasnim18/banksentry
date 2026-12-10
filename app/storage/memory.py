from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any


@dataclass
class StoredResponse:
    status: int
    body: dict[str, Any]


@dataclass
class SessionState:
    session_id: str
    condition: asyncio.Condition = field(default_factory=asyncio.Condition)
    next_seq: int = 1
    responses: dict[int, StoredResponse] = field(default_factory=dict)
    payloads: dict[int, str] = field(default_factory=dict)
    arrived_payloads: dict[int, str] = field(default_factory=dict)
    dropped: set[int] = field(default_factory=set)
    config: dict[str, Any] | None = None
    accounts: dict[str, Any] = field(default_factory=dict)
    rules: dict[str, Any] | None = None
    default: dict[str, str] | None = None
    history: list[dict[str, Any]] = field(default_factory=list)
    events: dict[int, dict[str, Any]] = field(default_factory=dict)
    holds: dict[int, dict[str, Any]] = field(default_factory=dict)
    hold_counts: dict[int, int] = field(default_factory=dict)
    confirmed_fraud: set[str] = field(default_factory=set)
    frozen: set[str] = field(default_factory=set)
    last_ts: Any | None = None


class MemoryStore:
    def __init__(self) -> None:
        self._sessions: dict[str, SessionState] = {}
        self._lock = asyncio.Lock()

    async def get_or_create(self, session_id: str) -> SessionState:
        async with self._lock:
            state = self._sessions.get(session_id)
            if state is None:
                state = SessionState(session_id=session_id)
                self._sessions[session_id] = state
            return state

    async def get(self, session_id: str) -> SessionState | None:
        async with self._lock:
            return self._sessions.get(session_id)
