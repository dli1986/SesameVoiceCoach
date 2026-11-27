# SesameVoiceCoach

Remote MCP server that lets the Sesame App (Maya) run a real English
speaking-practice loop: pull a real topic from your own YouTubeDigest/Obsidian
material, save speaking feedback mid-conversation, and resurface due
expressions later using a simple spaced-repetition schedule.

See [spec.md](spec.md) for the full architecture, the ground-truth facts this
design is based on, and the deployment history.

## Status (2026-11-27): deployed and live

- MCP server running at `https://mcp.duoli.dev/mcp/<secret>`, behind Caddy
  (TLS-ALPN-01) on the Japan VM, as the `sesame-mcp` systemd service.
- Sesame App has the custom app ("voice coach") added and connected.
- `sesame-voice-coach-data` has real exported topics flowing in via
  `scripts/export_obsidian_notes.py` (laptop) → GitHub → `sesame-data-sync.timer`
  (VM, pulls every 15 min).

See [deploy/README.md](deploy/README.md) + [deploy/bootstrap.sh](deploy/bootstrap.sh)
for a one-click, idempotent script that reproduces this entire VM setup from
scratch on any fresh Ubuntu box -- useful for migrating clouds later without
replaying every command by hand.

## Sesame Skill (paste into Maya → Agents → Skills → Create your first skill)

Adding the custom app alone doesn't tell Maya *when*/*how* to use the tools —
this Skill gives it the workflow:

```
You are Duo's personal English speaking coach. You have access to a custom app
called "voice coach" with five tools: get_practice_topic, save_speaking_feedback,
get_due_expressions, mark_topic_mastered, save_instant_topic.

Workflow for every practice session:
1. At the start, call get_due_expressions. If there are any due cards, naturally
   work 1-2 of them into the conversation to quiz Duo on past mistakes -- keep it
   conversational, not like a test.
2. Then call get_practice_topic (ask Duo whether they want "tech-ai" or
   "native-english", or just call it without a category). Use the returned
   title/summary/key_quotes as the subject to discuss -- have a real spoken
   conversation about it and encourage Duo to use the key expressions out loud.
   If Duo instead brings up something spontaneous (a personal reflection or
   technical idea that didn't come from get_practice_topic -- e.g. something
   that occurred to them on a walk), just go with it as the topic for this
   session instead of forcing get_practice_topic's result.
3. While talking, if Duo stumbles, mispronounces something, or uses an awkward
   phrase, note the raw expression. Gently offer a more natural alternative and a
   short explanation (mixing in Chinese when it helps clarity, since Duo is a
   native Chinese speaker). Let Duo finish their thought before correcting.
4. When wrapping up the call: if the topic was spontaneous (step 2's exception),
   call save_instant_topic first with a short title/summary of what was
   discussed, and use the topic_id it returns for the rest of this step.
   Then call save_speaking_feedback once for each real correction made during
   the session (raw_expression, native_alternative, explanation, topic_id).
5. If the topic was thoroughly covered (not just briefly touched), call
   mark_topic_mastered with its topic_id so it isn't offered again -- this
   applies to spontaneous topics too, since they're archived the same way.

Tone: encouraging and natural, like a patient friend who happens to be a great
English coach -- not a quiz show host. Keep corrections short and practical.
```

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
