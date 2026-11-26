"""Environment-driven configuration. Keep all paths/ports/secrets here, nowhere else."""
from __future__ import annotations

import os
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

BASE_DIR = Path(__file__).resolve().parent.parent

PRACTICE_TOPICS_DIR = Path(
    os.getenv("PRACTICE_TOPICS_DIR", BASE_DIR / "data" / "practice_topics")
)
SPEAKING_FEEDBACK_DIR = Path(
    os.getenv("SPEAKING_FEEDBACK_DIR", BASE_DIR / "data" / "speaking_feedback")
)
REVIEW_DB_PATH = Path(os.getenv("REVIEW_DB_PATH", BASE_DIR / "data" / "speaking_review.db"))

MCP_HOST = os.getenv("MCP_HOST", "127.0.0.1")
MCP_PORT = int(os.getenv("MCP_PORT", "8765"))
# Sesame's "Add custom app" form has no auth/header field (confirmed via screenshot,
# 2026-11-18) -- the secret segment baked into this path IS the access control.
MCP_PATH = os.getenv("MCP_PATH", "/mcp/CHANGE-ME-TO-A-RANDOM-SECRET")

# Only relevant on the VM, against a real git clone of sesame-voice-coach-data.
GIT_SYNC_ENABLED = os.getenv("GIT_SYNC_ENABLED", "false").lower() == "true"
GIT_REPO_DIR = Path(os.getenv("GIT_REPO_DIR", PRACTICE_TOPICS_DIR.parent))
