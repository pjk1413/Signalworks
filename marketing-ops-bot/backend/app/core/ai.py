"""Anthropic Claude helper for content generation and analysis.

Falls back to deterministic mock text when no API key is configured
or `anthropic_use_mock` is true — keeps local/dev and tests offline-safe.
"""

from __future__ import annotations

import logging
from typing import Any

from app.core.config import get_settings

logger = logging.getLogger(__name__)


def generate_text(
    prompt: str,
    *,
    system: str = "You are a marketing copy assistant.",
    max_tokens: int = 800,
) -> str:
    settings = get_settings()
    if settings.anthropic_use_mock or not settings.anthropic_api_key:
        return _mock_text(prompt, system=system)

    try:
        import anthropic  # type: ignore
    except ImportError as exc:
        raise RuntimeError("anthropic package is required for live AI generation") from exc

    client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
    message = client.messages.create(
        model=settings.anthropic_model,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": prompt}],
    )
    parts = [block.text for block in message.content if getattr(block, "type", None) == "text"]
    return "\n".join(parts).strip()


def generate_ad_copy_variants(
    *,
    product: str,
    audience: str,
    tone: str = "professional",
    count: int = 3,
) -> list[dict[str, Any]]:
    prompt = (
        f"Write {count} paid social ad copy variants for '{product}' "
        f"targeting '{audience}'. Tone: {tone}. "
        "For each variant return a headline (max 40 chars) and primary text (max 125 chars). "
        "Format as numbered list with Headline: and Text: lines."
    )
    raw = generate_text(
        prompt,
        system="You write concise, compliant paid social ad copy.",
    )
    return _parse_variants(raw, count=count, product=product)


def draft_social_post(
    *,
    platform: str,
    topic: str,
    audience: str = "",
    extra: str = "",
) -> str:
    prompt = (
        f"Draft a {platform} post about: {topic}. "
        f"Audience: {audience or 'general'}. {extra} "
        "Keep it natural, no hashtag spam, ready to publish after human review."
    )
    return generate_text(prompt, system=f"You draft {platform} posts for brand marketers.")


def _mock_text(prompt: str, *, system: str) -> str:
    lowered = prompt.lower()
    if "ad copy" in lowered or "headline" in lowered:
        return (
            "1. Headline: Unlock clearer results\n"
            "Text: See how teams cut wasted spend with smarter daily checks.\n"
            "2. Headline: Stop guessing on ads\n"
            "Text: Real metrics, human approval — before anything goes live.\n"
            "3. Headline: Budget that works harder\n"
            "Text: Shift dollars to winners. Pause what underperforms."
        )
    if "reddit" in lowered:
        return (
            "We've been experimenting with a human-in-the-loop marketing ops setup — "
            "curious if others here review every automated post before it ships? "
            f"(re: {prompt[:80]}…)"
        )
    if "facebook" in lowered or "post" in lowered:
        return (
            "Quick update from the team: we're doubling down on what already works "
            "and pausing noise. More soon — thanks for following along."
        )
    return f"[mock AI] {system[:40]}… → {prompt[:120]}"


def _parse_variants(raw: str, *, count: int, product: str) -> list[dict[str, Any]]:
    variants: list[dict[str, Any]] = []
    current: dict[str, Any] = {}
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        lower = line.lower()
        if lower.startswith("headline:"):
            if current.get("headline") and current.get("text"):
                variants.append(current)
                current = {}
            current["headline"] = line.split(":", 1)[1].strip()
        elif lower.startswith("text:"):
            current["text"] = line.split(":", 1)[1].strip()
        elif line[0].isdigit() and "." in line[:3] and "headline" not in current:
            # "1. something" fallback
            current["headline"] = line.split(".", 1)[1].strip()[:40]

    if current.get("headline") or current.get("text"):
        variants.append(current)

    while len(variants) < count:
        n = len(variants) + 1
        variants.append(
            {
                "headline": f"{product[:30]} idea {n}",
                "text": f"Mock variant {n} for {product}.",
            }
        )
    return variants[:count]
