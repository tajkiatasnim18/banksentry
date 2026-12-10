from __future__ import annotations

from typing import Any

from app.storage.memory import SessionState


class Ledger:
    def __init__(self, state: SessionState) -> None:
        self.state = state

    def account(self, account_id: str) -> dict[str, Any]:
        return self.state.accounts[account_id]

    def available(self, account_id: str) -> int:
        account = self.account(account_id)
        return account["balance"] - account["reserved"]

    def credit(self, account_id: str, amount: int) -> None:
        self.account(account_id)["balance"] += amount

    def debit(self, account_id: str, amount: int) -> None:
        self.account(account_id)["balance"] -= amount

    def reserve(self, account_id: str, amount: int) -> None:
        self.account(account_id)["reserved"] += amount

    def release(self, account_id: str, amount: int) -> None:
        self.account(account_id)["reserved"] -= amount

    def capture(self, account_id: str, amount: int) -> None:
        self.account(account_id)["reserved"] -= amount
        self.account(account_id)["balance"] -= amount

    def freeze(self, account_id: str) -> None:
        self.state.frozen.add(account_id)

    def is_frozen(self, account_id: str) -> bool:
        return account_id in self.state.frozen
