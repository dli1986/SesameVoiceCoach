"""Laptop-side exporter: reads the ".topic.json" sidecar files that
youtube-digest/scripts/copilot_proxy.py writes next to each saved Engineering
English note (see that file's `obsidian_save_note` handler) via Obsidian's
Local REST API, and writes them into a sesame-voice-coach-data git clone's
`topics/` folder as Topic-schema JSON for the VM to `git pull`.

This only runs on this machine, where Obsidian + the Local REST API plugin are
actually alive (127.0.0.1:27123) -- see SesameVoiceCoach/spec.md chapters 4/5.
Confirmed working against the real vault multiple times (2026-11-27): all 10
Engineering English videos exported and pushed successfully.

There is currently no "tech-ai" vs "native-english" category signal anywhere
in the saved data, so --category is applied uniformly to every exported topic
until a real per-note category field exists.

Required before running -- set these once per shell session (values match the
real Obsidian Local REST API plugin config in youtube-digest/.env):
    $env:OBSIDIAN_API_KEY = "<copy from youtube-digest/.env's OBSIDIAN_API_KEY>"
Optional (only if not using the defaults below):
    $env:OBSIDIAN_BASE_URL = "http://127.0.0.1:27123"
    $env:OBSIDIAN_VAULT_FOLDER = "Engineering English"

Typical workflow after saving new videos in youtube-digest:
    python scripts/export_obsidian_notes.py --dry-run          # see what's new, writes nothing
    python scripts/export_obsidian_notes.py --push              # write + commit + push for real

--repo-dir defaults to the laptop's real local clone of sesame-voice-coach-data
(C:\\Users\\dli\\Projects\\MyTest\\sesame-voice-coach-data); pass --repo-dir to
override if you ever clone it somewhere else.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from server.git_sync import commit_and_push  # noqa: E402

OBSIDIAN_BASE_URL = os.getenv("OBSIDIAN_BASE_URL", "http://127.0.0.1:27123")
OBSIDIAN_API_KEY = os.getenv("OBSIDIAN_API_KEY", "")
OBSIDIAN_VAULT_FOLDER = os.getenv("OBSIDIAN_VAULT_FOLDER", "Engineering English")


def _slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "topic"


def list_topic_json_files(client: httpx.Client) -> list[str]:
    resp = client.get(f"/vault/{OBSIDIAN_VAULT_FOLDER}/Videos/")
    resp.raise_for_status()
    return [f for f in resp.json().get("files", []) if f.endswith(".topic.json")]


def fetch_sidecar(client: httpx.Client, filename: str) -> dict:
    resp = client.get(f"/vault/{OBSIDIAN_VAULT_FOLDER}/Videos/{filename}")
    resp.raise_for_status()
    return json.loads(resp.text)


def sidecar_to_topic(sidecar: dict, category: str) -> dict:
    title = sidecar.get("video_title") or "untitled"
    return {
        "topic_id": _slugify(title),
        "category": category,
        "title": title,
        "source_type": "youtube_digest",
        "status": "new",
        "summary_overview": "",  # No video-level overview field exists in the source data yet.
        "terms": sidecar.get("terms", []),
        "expressions": sidecar.get("expressions", []),
        "created_at": sidecar.get("saved_at", ""),
        "updated_at": None,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--repo-dir",
        default=r"C:\Users\dli\Projects\MyTest\sesame-voice-coach-data",
        help="Path to the sesame-voice-coach-data git clone (default: the laptop's real local clone)",
    )
    parser.add_argument("--category", default="tech-ai", help="Category tag applied to every exported topic")
    parser.add_argument("--push", action="store_true", help="git add/commit/push after exporting")
    parser.add_argument("--dry-run", action="store_true", help="List what would be exported, write nothing")
    args = parser.parse_args()

    if not OBSIDIAN_API_KEY:
        print(
            "OBSIDIAN_API_KEY is not set -- copy the value from youtube-digest/.env first:\n"
            '    $env:OBSIDIAN_API_KEY = "<the value>"',
        )
        sys.exit(1)

    topics_dir = Path(args.repo_dir) / "topics"

    headers = {"Authorization": f"Bearer {OBSIDIAN_API_KEY}"} if OBSIDIAN_API_KEY else {}
    with httpx.Client(base_url=OBSIDIAN_BASE_URL, headers=headers, timeout=10) as client:
        filenames = list_topic_json_files(client)
        print(f"Found {len(filenames)} topic.json sidecar(s) in the vault.")
        if args.dry_run:
            for f in filenames:
                print(f"  - {f}")
            return

        topics_dir.mkdir(parents=True, exist_ok=True)
        exported = 0
        for filename in filenames:
            sidecar = fetch_sidecar(client, filename)
            topic = sidecar_to_topic(sidecar, args.category)
            out_path = topics_dir / f"{topic['topic_id']}.json"
            if out_path.exists():
                continue  # Don't clobber an already-exported/possibly-discussed topic
            out_path.write_text(json.dumps(topic, ensure_ascii=False, indent=2), encoding="utf-8")
            exported += 1

    print(f"Exported {exported} new topic(s) to {topics_dir}")
    if args.push:
        # Always attempt commit/push, not just when this run found new topics --
        # a prior run's files can be stuck on disk but never committed (e.g. a
        # transient git/network failure), and out_path.exists() would otherwise
        # make those permanently invisible to future --push runs.
        message = f"Export {exported} new practice topic(s)" if exported else "Sync pending exported topic(s)"
        ok = commit_and_push(Path(args.repo_dir), message)
        print("Pushed to git." if ok else "git push skipped/failed -- check logs.")
        if ok:
            print(
                "VM will auto-pull within 15 min (sesame-data-sync.timer), or trigger now:\n"
                "    sudo systemctl start sesame-data-sync.service"
            )


if __name__ == "__main__":
    main()
