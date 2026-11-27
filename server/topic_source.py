"""Practice-topic storage, abstracted so future input sources (RSS, podcasts, web
clips -- see youtube-digest/TODOlistAndIntegratingWithPCA.md's Input Layer idea)
can plug in later without touching the MCP tool layer in server/app.py."""
from __future__ import annotations

import json
import random
import re
import secrets
import unicodedata
from abc import ABC, abstractmethod
from pathlib import Path

from .git_sync import commit_and_push
from .models import Topic, utcnow_iso


def _slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "topic"


class PracticeTopicSource(ABC):
    @abstractmethod
    def pick_topic(self, category: str | None = None) -> Topic | None: ...

    @abstractmethod
    def mark_mastered(self, topic_id: str) -> bool: ...

    @abstractmethod
    def create_topic(self, title: str, summary: str, category: str) -> str: ...


class JsonFileTopicSource(PracticeTopicSource):
    """Reads one JSON file per topic from a directory -- the git-pulled mirror
    on the VM, or a local fixtures folder during development."""

    def __init__(
        self,
        topics_dir: Path,
        git_sync_enabled: bool = False,
        git_repo_dir: Path | None = None,
    ):
        self.topics_dir = Path(topics_dir)
        self.topics_dir.mkdir(parents=True, exist_ok=True)
        self.git_sync_enabled = git_sync_enabled
        self.git_repo_dir = Path(git_repo_dir) if git_repo_dir else self.topics_dir.parent

    def _load_all(self) -> list[tuple[Path, Topic]]:
        topics = []
        for path in sorted(self.topics_dir.glob("*.json")):
            try:
                topics.append((path, Topic.from_dict(json.loads(path.read_text(encoding="utf-8")))))
            except (json.JSONDecodeError, TypeError, KeyError):
                continue  # Skip a malformed file rather than crash a live tool call
        return topics

    def pick_topic(self, category: str | None = None) -> Topic | None:
        candidates = [
            t
            for _, t in self._load_all()
            if t.status == "new" and (category is None or t.category == category)
        ]
        if not candidates:
            return None
        return random.choice(candidates)

    def mark_mastered(self, topic_id: str) -> bool:
        path = self.topics_dir / f"{topic_id}.json"
        if not path.exists():
            return False
        topic = Topic.from_dict(json.loads(path.read_text(encoding="utf-8")))
        topic.status = "discussed"
        topic.updated_at = utcnow_iso()
        path.write_text(json.dumps(topic.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        if self.git_sync_enabled:
            commit_and_push(self.git_repo_dir, f"Mark topic {topic_id} as discussed")
        return True

    def create_topic(self, title: str, summary: str, category: str) -> str:
        """Archives a topic that didn't come from the synced archive -- e.g. a
        spontaneous idea raised live in conversation. Random suffix avoids
        collisions since, unlike video titles, these have no natural unique key."""
        topic_id = f"instant-{_slugify(title)}-{secrets.token_hex(3)}"
        topic = Topic(
            topic_id=topic_id,
            category=category,
            title=title,
            source_type="instant_idea",
            status="new",
            summary_overview=summary,
        )
        path = self.topics_dir / f"{topic_id}.json"
        path.write_text(json.dumps(topic.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        if self.git_sync_enabled:
            commit_and_push(self.git_repo_dir, f"Add instant topic {topic_id}")
        return topic_id
