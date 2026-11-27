"""Thin wrapper around `git add/commit/push`, used only when GIT_SYNC_ENABLED.

Failures are logged but never raised -- a sync hiccup must not break a live
MCP tool call; the data is already written to disk, sync is best-effort.
"""
from __future__ import annotations

import logging
import subprocess
import threading
from pathlib import Path

logger = logging.getLogger(__name__)

# The laptop-side export script pushes to this same repo independently, and
# FastMCP can field concurrent tool calls -- serialize all git operations so
# two in-flight commits/pushes never race on .git/index.lock or each other.
_lock = threading.Lock()


def commit_and_push(repo_dir: Path, message: str) -> bool:
    with _lock:
        try:
            subprocess.run(["git", "add", "."], cwd=repo_dir, check=True, capture_output=True)
            result = subprocess.run(
                ["git", "commit", "-m", message], cwd=repo_dir, capture_output=True, text=True
            )
            if result.returncode != 0 and "nothing to commit" not in result.stdout:
                logger.warning("git commit failed: %s", result.stdout + result.stderr)
                return False
            # Rebase onto whatever the laptop export script already pushed,
            # so our push doesn't get rejected as non-fast-forward.
            pull_result = subprocess.run(
                ["git", "pull", "--rebase"], cwd=repo_dir, capture_output=True, text=True
            )
            if pull_result.returncode != 0:
                logger.warning(
                    "git pull --rebase failed: %s", pull_result.stdout + pull_result.stderr
                )
                return False
            subprocess.run(["git", "push"], cwd=repo_dir, check=True, capture_output=True)
            return True
        except (subprocess.CalledProcessError, FileNotFoundError) as exc:
            logger.warning("git sync skipped (%s)", exc)
            return False
