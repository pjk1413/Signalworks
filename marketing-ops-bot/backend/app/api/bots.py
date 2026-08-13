"""Bot HTTP routes."""

from __future__ import annotations

from fastapi import APIRouter, Response

from app.core import bots as bots_service
from app.core.models import Bot, BotCreate, BotUpdate

router = APIRouter(prefix="/api/bots", tags=["bots"])


@router.post("", response_model=Bot, status_code=201)
def create_bot(payload: BotCreate) -> Bot:
    return bots_service.create_bot(payload)


@router.get("", response_model=list[Bot])
def list_bots() -> list[Bot]:
    return bots_service.list_bots()


@router.get("/{bot_id}", response_model=Bot)
def get_bot(bot_id: str) -> Bot:
    return bots_service.get_bot(bot_id)


@router.patch("/{bot_id}", response_model=Bot)
def update_bot(bot_id: str, payload: BotUpdate) -> Bot:
    return bots_service.update_bot(bot_id, payload)


@router.delete("/{bot_id}", status_code=204)
def delete_bot(bot_id: str) -> Response:
    bots_service.delete_bot(bot_id)
    return Response(status_code=204)
