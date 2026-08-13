"""LinkedIn adapter stub — partner approval is a longer track; deferred for v1."""

from __future__ import annotations

from typing import Any

from app.adapters.base import PlatformAdapter


class LinkedInAdapter(PlatformAdapter):
    platform = "linkedin"

    def fetch_metrics(self, account_id: str, params: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError("LinkedIn adapter is not available in v1 (coming later)")

    def propose_actions(self, account_id: str, context: dict[str, Any]) -> list[dict[str, Any]]:
        raise NotImplementedError("LinkedIn adapter is not available in v1 (coming later)")

    def execute_action(self, account_id: str, proposed_action: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError("LinkedIn adapter is not available in v1 (coming later)")


def get_linkedin_adapter(**_kwargs) -> LinkedInAdapter:
    return LinkedInAdapter()
