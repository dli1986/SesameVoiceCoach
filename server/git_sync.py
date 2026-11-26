"""Thin wrapper around `git add/commit/push`, used only when GIT_SYNC_ENABLED.

Failures are logged but never raised -- a sync hiccup must not break a live
MCP tool call; the data is already written to disk, sync is best-effort.
"""
from __future__ import annotations

import logging
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)


def commit_and_push(repo_dir: Path, message: str) -> bool:
    try:
        subprocess.run(["git", "add", "."], cwd=repo_dir, check=True, capture_output=True)
        result = subprocess.run(
            ["git", "commit", "-m", message], cwd=repo_dir, capture_output=True, text=True
        )
        if result.returncode != 0 and "nothing to commit" not in result.stdout:
            logger.warning("git commit failed: %s", result.stdout + result.stderr)
            return False
        subprocess.run(["git", "push"], cwd=repo_dir, check=True, capture_output=True)
        return True
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        logger.warning("git sync skipped (%s)", exc)
        return False
