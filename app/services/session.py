from __future__ import annotations

import asyncio
import json
from typing import Any

from app.models.errors import (
    INVALID_FIELD,
    PAYLOAD_MISMATCH,
    STALE_SEQ,
    UNKNOWN_SESSION,
    ApiError,
)
from app.models.validation import validate_account, validate_event
from app.services.pipeline import process_event
from app.storage.memory import MemoryStore, StoredResponse
from app.utils.timeutil import parse_timestamp


class SessionStore:
    def __init__(self, memory: MemoryStore) -> None:
        self.memory = memory

    @staticmethod
    def _canonical(payload: dict[str, Any]) -> str:
        return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)

    async def decide(self, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        event_type = payload.get("type")
        session_id = payload.get("session_id")
        seq = payload.get("seq")

        validate_event(payload)
        if not isinstance(session_id, str):
            raise INVALID_FIELD
        if not isinstance(seq, int) or isinstance(seq, bool):
            raise INVALID_FIELD
        if event_type == "SESSION_START":
            state = await self.memory.get_or_create(session_id)
        else:
            state = await self.memory.get(session_id)
            if state is None:
                raise UNKNOWN_SESSION

        canonical = self._canonical(payload)
        async with state.condition:
            if seq in state.responses:
                if state.payloads[seq] != canonical:
                    raise PAYLOAD_MISMATCH
                stored = state.responses[seq]
                return stored.status, stored.body
            if seq in state.arrived_payloads:
                if state.arrived_payloads[seq] != canonical:
                    raise PAYLOAD_MISMATCH
            elif seq in state.dropped:
                raise STALE_SEQ
            else:
                state.arrived_payloads[seq] = canonical

            if state.config is not None:
                try:
                    validate_account(payload, set(state.accounts))
                except ApiError:
                    state.arrived_payloads.pop(seq, None)
                    raise

            while state.next_seq < seq:
                gap_timeout = 1.5
                if state.config is not None:
                    gap_timeout = state.config["gap_timeout_ms"] / 1000
                try:
                    await asyncio.wait_for(
                        state.condition.wait(), timeout=gap_timeout
                    )
                except asyncio.TimeoutError:
                    arrived = sorted(
                        number
                        for number in state.arrived_payloads
                        if state.next_seq <= number < seq
                    )
                    first_arrived = arrived[0] if arrived else seq
                    for missing in range(state.next_seq, first_arrived):
                        state.dropped.add(missing)
                    state.next_seq = first_arrived
                    state.condition.notify_all()

            if seq < state.next_seq:
                if seq in state.dropped:
                    raise STALE_SEQ
                if seq in state.responses:
                    stored = state.responses[seq]
                    return stored.status, stored.body
                raise STALE_SEQ

            if seq != state.next_seq:
                raise STALE_SEQ

            current_ts = parse_timestamp(payload["ts"])
            if state.last_ts is not None and current_ts <= state.last_ts:
                state.arrived_payloads.pop(seq, None)
                raise INVALID_FIELD

            status, body = process_event(state, payload)
            state.responses[seq] = StoredResponse(status=status, body=body)
            state.payloads[seq] = canonical
            state.events[seq] = payload
            state.last_ts = current_ts
            state.next_seq += 1
            state.condition.notify_all()
            return status, body
