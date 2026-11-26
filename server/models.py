"""Shared data shapes for practice topics and spaced-repetition feedback cards."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class Topic:
    """A single practice topic. `terms`/`expressions` reuse the exact schema
    already produced by youtube-digest's Engineering English prompt mode
    (see youtube-digest/prompts/engineering-english.md) -- not reinvented here."""

    topic_id: str
    category: str
    title: str
    source_type: str = "youtube_digest"
    status: str = "new"  # "new" | "discussed"
    summary_overview: str = ""
    terms: list[dict[str, Any]] = field(default_factory=list)
    expressions: list[dict[str, Any]] = field(default_factory=list)
    created_at: str = field(default_factory=utcnow_iso)
    updated_at: str | None = None

    def key_quotes(self, limit: int = 5) -> list[str]:
        """Pick the highest-quality expressions/terms to surface as discussion prompts."""
        quotes = [
            e["text"]
            for e in self.expressions
            if e.get("quality", "A") in ("A", "B") and e.get("text")
        ]
        quotes += [t["text"] for t in self.terms if t.get("text")]
        return quotes[:limit]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Topic:
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in data.items() if k in known})


@dataclass
class FeedbackCard:
    id: int
    topic_id: str | None
    raw_expression: str
    native_alternative: str
    explanation: str
    created_at: str
    last_reviewed_at: str | None
    review_count: int
    interval_days: int
    next_review_at: str
