"""Common platform adapter interface.

`execute_action` must only be called from the post-approval execute step —
never from `propose_actions` or from within a task type.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class PlatformAdapter(ABC):
    platform: str

    @abstractmethod
    def fetch_metrics(self, account_id: str, params: dict[str, Any]) -> dict[str, Any]:
        """Read-only metrics pull. Safe to call in live or test mode."""

    @abstractmethod
    def propose_actions(self, account_id: str, context: dict[str, Any]) -> list[dict[str, Any]]:
        """Return action *proposals* only — never call platform write APIs."""

    @abstractmethod
    def execute_action(self, account_id: str, proposed_action: dict[str, Any]) -> dict[str, Any]:
        """Perform a real platform write. Approval gate only."""
