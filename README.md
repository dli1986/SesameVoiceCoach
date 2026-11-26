# SesameVoiceCoach

Remote MCP server that lets the Sesame App (Maya) run a real English
speaking-practice loop: pull a real topic from your own YouTubeDigest/Obsidian
material, save speaking feedback mid-conversation, and resurface due
expressions later using a simple spaced-repetition schedule.

See [spec.md](spec.md) for the full architecture, the ground-truth facts this
design is based on, and the open questions still blocking VM deployment.

## What's built so far (local-only, nothing deployed yet)

- `server/` — the FastMCP server itself (`get_practice_topic`,
  `save_speaking_feedback`, `get_due_expressions`, `mark_topic_mastered`),
  backed by a JSON-file topic store and a SQLite feedback/review store.
- `scripts/export_obsidian_notes.py` — laptop-side script that reads the
  `.topic.json` sidecars `youtube-digest/scripts/copilot_proxy.py` now writes
  next to each saved Engineering English note, and turns them into topic files
  for a (not-yet-created) `sesame-voice-coach-data` git repo.
- `tests/` — unit tests for the topic store and review store (no network, no
  Obsidian/VM required to run these).

Nothing here talks to the Japan VM, Caddy, or git push/pull yet — that's the
next layer, blocked on the open questions in spec.md chapter 8.

## Run locally

```powershell
C:\Users\dli\Projects\MyTest\MyTest\Scripts\activate.bat
cd SesameVoiceCoach
pip install -r requirements.txt
python -m pytest tests -q        # unit tests, no external services needed
python -m server.app             # starts the MCP server on http://127.0.0.1:8765/mcp/...
```

Copy `.env.example` to `.env` and adjust `MCP_PATH` to a real random secret
before ever exposing this past localhost.

`data/practice_topics/sample-topic.json` is a fixture so `get_practice_topic`
has something to return without needing a real Obsidian export yet.
