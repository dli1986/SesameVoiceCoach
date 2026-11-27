"""Sesame Voice Coach MCP server.

Exposes 4 tools over Streamable HTTP so Maya (Sesame App -> Apps -> Add custom
app -> Remote MCP server URL) can run a real English-speaking practice loop
against real personal data instead of a static Skill prompt.

Auth note: Sesame's "Add custom app" form only has Name + Remote MCP server URL
(no header/token field, confirmed via screenshot 2026-11-18) -- so the only
access control this client can actually exercise is the secret segment baked
into MCP_PATH (see server/config.py). Don't wire up a bearer-token
TokenVerifier here; Sesame has no field to send one through. Revisit only if
real-world testing shows Sesame performs the MCP OAuth-discovery flow
automatically.

Run locally:
    python -m server.app
"""
from __future__ import annotations

from datetime import date

from fastmcp import FastMCP

from . import config
from .git_sync import commit_and_push
from .review_store import SqliteReviewStore
from .topic_source import JsonFileTopicSource

mcp = FastMCP(name="Sesame Voice Coach")

topic_source = JsonFileTopicSource(
    config.PRACTICE_TOPICS_DIR,
    git_sync_enabled=config.GIT_SYNC_ENABLED,
    git_repo_dir=config.GIT_REPO_DIR,
)
review_store = SqliteReviewStore(
    config.REVIEW_DB_PATH,
    git_sync_enabled=config.GIT_SYNC_ENABLED,
    git_repo_dir=config.GIT_REPO_DIR,
)


def _append_markdown_snapshot(
    card_id: int, topic_id: str | None, raw_expression: str, native_alternative: str, explanation: str
) -> None:
    """Human-readable companion to the SQLite row -- spec.md Tool 2 wants both."""
    config.SPEAKING_FEEDBACK_DIR.mkdir(parents=True, exist_ok=True)
    path = config.SPEAKING_FEEDBACK_DIR / f"{date.today().isoformat()}-speaking.md"
    entry = (
        f"\n---\n\n"
        f"- **Card ID**: {card_id}\n"
        f"- **Topic**: {topic_id or '-'}\n"
        f"- **Raw**: {raw_expression}\n"
        f"- **Native alternative**: {native_alternative}\n"
        f"- **Explanation**: {explanation}\n"
    )
    with path.open("a", encoding="utf-8") as f:
        f.write(entry)
    if config.GIT_SYNC_ENABLED:
        commit_and_push(config.GIT_REPO_DIR, f"Add speaking feedback snapshot (card {card_id})")


@mcp.tool()
def get_practice_topic(category: str | None = None) -> dict:
    """Pick an undiscussed practice topic (optionally filtered by category:
    'tech-ai' or 'native-english') from the synced YouTubeDigest/Obsidian archive."""
    topic = topic_source.pick_topic(category)
    if topic is None:
        return {"found": False}
    return {
        "found": True,
        "topic_id": topic.topic_id,
        "title": topic.title,
        "summary_overview": topic.summary_overview,
        "key_quotes": topic.key_quotes(),
    }


@mcp.tool()
def save_speaking_feedback(
    raw_expression: str,
    native_alternative: str,
    explanation: str,
    topic_id: str | None = None,
) -> dict:
    """Call when wrapping up a call: persist a stumble/correction as a
    structured, spaced-repetition-scheduled feedback card."""
    card = review_store.add_feedback(topic_id, raw_expression, native_alternative, explanation)
    _append_markdown_snapshot(card.id, topic_id, raw_expression, native_alternative, explanation)
    return {"saved": True, "card_id": card.id, "next_review_at": card.next_review_at}


@mcp.tool()
def get_due_expressions() -> dict:
    """Return speaking-feedback cards due for review today, to let Maya quiz
    the user on them naturally during a conversation."""
    due = review_store.get_due()
    return {
        "due_list": [
            {
                "card_id": c.id,
                "topic_id": c.topic_id,
                "raw_expression": c.raw_expression,
                "native_alternative": c.native_alternative,
                "explanation": c.explanation,
            }
            for c in due
        ]
    }


@mcp.tool()
def mark_topic_mastered(topic_id: str) -> dict:
    """Mark a topic as already discussed so get_practice_topic stops offering it again."""
    return {"marked": topic_source.mark_mastered(topic_id)}


@mcp.tool()
def save_instant_topic(title: str, summary: str, category: str | None = None) -> dict:
    """Archive a spontaneous topic that came up live in conversation (not pulled
    from the synced YouTubeDigest/Obsidian archive) -- e.g. a personal or
    technical idea Duo brings up during a walk. Returns a topic_id usable with
    save_speaking_feedback/mark_topic_mastered just like a repo-sourced topic,
    and it will be eligible for get_practice_topic in future sessions too."""
    topic_id = topic_source.create_topic(title, summary, category or "instant-idea")
    return {"topic_id": topic_id}


if __name__ == "__main__":
    # access_log=False: the secret MCP_PATH segment is the only auth control
    # here, so it must never be written to uvicorn's request log.
    mcp.run(
        transport="http",
        host=config.MCP_HOST,
        port=config.MCP_PORT,
        path=config.MCP_PATH,
        uvicorn_config={"access_log": False},
    )
