"""SQLite-backed spaced-repetition store for speaking-practice feedback cards.

Deliberately a simple fixed-step Ebbinghaus schedule, not full SM-2 with ease
factors: the 4 MCP tools in spec.md give Maya no way to report recall quality
back, so there is nothing to feed an ease-factor adjustment with. Field names
intentionally echo PersonalCognitiveAgent's KnowledgeNode (review_count /
interval-style fields) so this data could be imported into PCA later without
a schema rewrite, if that integration ever happens (currently undecided).
"""
from __future__ import annotations

import sqlite3
from abc import ABC, abstractmethod
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .git_sync import commit_and_push
from .models import FeedbackCard, utcnow_iso

# Fixed Ebbinghaus-ish steps (days), indexed by review_count, clamped at the last step.
REVIEW_INTERVALS_DAYS = [1, 3, 7, 14, 30]


class ReviewStore(ABC):
    @abstractmethod
    def add_feedback(
        self,
        topic_id: str | None,
        raw_expression: str,
        native_alternative: str,
        explanation: str,
    ) -> FeedbackCard: ...

    @abstractmethod
    def get_due(self, now: datetime | None = None) -> list[FeedbackCard]: ...


class SqliteReviewStore(ReviewStore):
    def __init__(
        self,
        db_path: Path,
        git_sync_enabled: bool = False,
        git_repo_dir: Path | None = None,
    ):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.git_sync_enabled = git_sync_enabled
        self.git_repo_dir = Path(git_repo_dir) if git_repo_dir else self.db_path.parent
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with closing(self._connect()) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS feedback_cards (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    topic_id TEXT,
                    raw_expression TEXT NOT NULL,
                    native_alternative TEXT NOT NULL,
                    explanation TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    last_reviewed_at TEXT,
                    review_count INTEGER NOT NULL DEFAULT 0,
                    interval_days INTEGER NOT NULL DEFAULT 1,
                    next_review_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def add_feedback(self, topic_id, raw_expression, native_alternative, explanation) -> FeedbackCard:
        now = datetime.now(timezone.utc)
        next_review_at = now + timedelta(days=REVIEW_INTERVALS_DAYS[0])
        with closing(self._connect()) as conn:
            cur = conn.execute(
                """
                INSERT INTO feedback_cards
                    (topic_id, raw_expression, native_alternative, explanation,
                     created_at, review_count, interval_days, next_review_at)
                VALUES (?, ?, ?, ?, ?, 0, ?, ?)
                """,
                (
                    topic_id,
                    raw_expression,
                    native_alternative,
                    explanation,
                    utcnow_iso(),
                    REVIEW_INTERVALS_DAYS[0],
                    next_review_at.isoformat(),
                ),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM feedback_cards WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
            card = self._row_to_card(row)
        if self.git_sync_enabled:
            commit_and_push(self.git_repo_dir, "Add speaking feedback card")
        return card

    def get_due(self, now: datetime | None = None) -> list[FeedbackCard]:
        now = now or datetime.now(timezone.utc)
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM feedback_cards WHERE next_review_at <= ? ORDER BY next_review_at ASC",
                (now.isoformat(),),
            ).fetchall()
            # Surfacing a card in the due list *is* the review touch here -- the 4
            # defined tools give Maya no separate "report recall quality" call --
            # so advance it first and return the post-advance state.
            due: list[FeedbackCard] = []
            for row in rows:
                next_index = min(row["review_count"] + 1, len(REVIEW_INTERVALS_DAYS) - 1)
                interval = REVIEW_INTERVALS_DAYS[next_index]
                last_reviewed_at = now.isoformat()
                next_review_at = (now + timedelta(days=interval)).isoformat()
                conn.execute(
                    """
                    UPDATE feedback_cards
                    SET review_count = review_count + 1,
                        interval_days = ?,
                        last_reviewed_at = ?,
                        next_review_at = ?
                    WHERE id = ?
                    """,
                    (interval, last_reviewed_at, next_review_at, row["id"]),
                )
                due.append(
                    FeedbackCard(
                        id=row["id"],
                        topic_id=row["topic_id"],
                        raw_expression=row["raw_expression"],
                        native_alternative=row["native_alternative"],
                        explanation=row["explanation"],
                        created_at=row["created_at"],
                        last_reviewed_at=last_reviewed_at,
                        review_count=row["review_count"] + 1,
                        interval_days=interval,
                        next_review_at=next_review_at,
                    )
                )
            conn.commit()
        if due and self.git_sync_enabled:
            commit_and_push(self.git_repo_dir, "Advance due speaking feedback cards")
        return due

    @staticmethod
    def _row_to_card(row: sqlite3.Row) -> FeedbackCard:
        return FeedbackCard(
            id=row["id"],
            topic_id=row["topic_id"],
            raw_expression=row["raw_expression"],
            native_alternative=row["native_alternative"],
            explanation=row["explanation"],
            created_at=row["created_at"],
            last_reviewed_at=row["last_reviewed_at"],
            review_count=row["review_count"],
            interval_days=row["interval_days"],
            next_review_at=row["next_review_at"],
        )
