"""Resolve platform key → adapter instance."""

from __future__ import annotations

from typing import Callable

from fastapi import HTTPException, status

from app.adapters.base import PlatformAdapter
from app.adapters.facebook_organic import get_facebook_organic_adapter
from app.adapters.google_ads import get_google_ads_adapter
from app.adapters.linkedin import get_linkedin_adapter
from app.adapters.meta_ads import get_meta_ads_adapter
from app.adapters.reddit import get_reddit_adapter

AdapterFactory = Callable[..., PlatformAdapter]

_FACTORIES: dict[str, AdapterFactory] = {
    "google_ads": get_google_ads_adapter,
    "meta_ads": get_meta_ads_adapter,
    "facebook_organic": get_facebook_organic_adapter,
    "reddit": get_reddit_adapter,
    "linkedin": get_linkedin_adapter,
}


def get_adapter(platform: str, **kwargs) -> PlatformAdapter:
    factory = _FACTORIES.get(platform)
    if factory is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No adapter registered for platform: {platform}",
        )
    return factory(**kwargs)


def list_platforms() -> list[dict[str, str]]:
    return [
        {"key": "google_ads", "name": "Google Ads", "status": "available"},
        {"key": "meta_ads", "name": "Meta Ads", "status": "available"},
        {"key": "facebook_organic", "name": "Facebook organic", "status": "available"},
        {"key": "reddit", "name": "Reddit", "status": "available"},
        {"key": "linkedin", "name": "LinkedIn", "status": "coming_later"},
    ]


def register_adapter(platform: str, factory: AdapterFactory) -> None:
    """Test / extension hook."""
    _FACTORIES[platform] = factory
