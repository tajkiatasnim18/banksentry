from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.models.errors import BAD_JSON, ApiError
from app.services.session import SessionStore


router = APIRouter()


def _reject_constant(_: str) -> Any:
    raise ValueError


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/decide")
async def decide(request: Request) -> JSONResponse:
    try:
        body = await request.body()
        payload = json.loads(body, parse_constant=_reject_constant)
        if not isinstance(payload, dict):
            raise BAD_JSON
        store: SessionStore = request.app.state.store
        status, response = await store.decide(payload)
        return JSONResponse(status_code=status, content=response)
    except ApiError as exc:
        return JSONResponse(status_code=exc.status, content={"error": exc.code})
    except (json.JSONDecodeError, UnicodeDecodeError, ValueError, TypeError):
        return JSONResponse(status_code=400, content={"error": "MALFORMED_JSON"})
