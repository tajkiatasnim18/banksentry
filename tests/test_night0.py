from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from typing import Any

from fastapi.testclient import TestClient

from app.main import app
from app.services.session import SessionStore
from app.storage.memory import MemoryStore


def _night0_path() -> Path:
    candidates = [
        Path(__file__).resolve().parent / "fixtures" / "Night_Watch_Night_0.json",
        Path.home()
        / "Downloads"
        / "BYTECITY_AIHackathon_RUET_CSEFEST_2K27 (2)"
        / "problem_set"
        / "Night_Watch_Night_0.json",
        Path.home()
        / "Downloads"
        / "BYTECITY_AIHackathon_RUET_CSEFEST_2K27"
        / "problem_set"
        / "Night_Watch_Night_0.json",
    ]
    return next(path for path in candidates if path.exists())


def test_night0_replay_in_wave_order() -> None:
    night = json.loads(_night0_path().read_text())
    app.state.store = SessionStore(MemoryStore())

    with TestClient(app) as client:
        oo = {
            delivery["event"]["seq"]: delivery
            for delivery in night["deliveries"]
            if delivery["wave"] == "ooo"
        }
        for delivery in night["deliveries"]:
            seq = delivery["event"]["seq"]
            if delivery["wave"] == "ooo":
                if seq == 3:
                    continue
                barrier = Barrier(2)

                def send(seq: int) -> Any:
                    barrier.wait()
                    return client.post("/decide", json=oo[seq]["event"])

                with ThreadPoolExecutor(max_workers=2) as pool:
                    futures = [pool.submit(send, seq) for seq in (4, 3)]
                    responses = [future.result() for future in futures]
                for response, expected_seq in zip(responses, (4, 3)):
                    expected = oo[expected_seq]
                    assert response.status_code == expected["status"]
                    assert response.json() == expected["body"]
                continue
            response = client.post("/decide", json=delivery["event"])
            assert response.status_code == delivery["status"]
            assert response.json() == delivery["body"]
