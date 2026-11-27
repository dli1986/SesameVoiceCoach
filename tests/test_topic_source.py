import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from server.topic_source import JsonFileTopicSource  # noqa: E402


def _write_topic(tmp_dir: Path, topic_id: str, category: str, status: str = "new") -> None:
    data = {
        "topic_id": topic_id,
        "category": category,
        "title": f"Title {topic_id}",
        "status": status,
        "terms": [],
        "expressions": [{"text": "a reusable phrase", "quality": "A"}],
    }
    (tmp_dir / f"{topic_id}.json").write_text(json.dumps(data), encoding="utf-8")


def test_pick_topic_filters_by_category_and_status(tmp_path):
    _write_topic(tmp_path, "topic-a", "tech-ai", status="new")
    _write_topic(tmp_path, "topic-b", "native-english", status="new")
    _write_topic(tmp_path, "topic-c", "tech-ai", status="discussed")

    source = JsonFileTopicSource(tmp_path)

    picked = source.pick_topic(category="native-english")
    assert picked is not None
    assert picked.topic_id == "topic-b"

    picked_any_tech = source.pick_topic(category="tech-ai")
    assert picked_any_tech is not None
    assert picked_any_tech.topic_id == "topic-a"  # topic-c is already "discussed"


def test_pick_topic_returns_none_when_nothing_matches(tmp_path):
    _write_topic(tmp_path, "topic-a", "tech-ai", status="discussed")
    source = JsonFileTopicSource(tmp_path)
    assert source.pick_topic(category="tech-ai") is None


def test_mark_mastered_flips_status_and_persists(tmp_path):
    _write_topic(tmp_path, "topic-a", "tech-ai", status="new")
    source = JsonFileTopicSource(tmp_path)

    assert source.mark_mastered("topic-a") is True
    assert source.pick_topic(category="tech-ai") is None

    on_disk = json.loads((tmp_path / "topic-a.json").read_text(encoding="utf-8"))
    assert on_disk["status"] == "discussed"


def test_mark_mastered_returns_false_for_unknown_topic(tmp_path):
    source = JsonFileTopicSource(tmp_path)
    assert source.mark_mastered("does-not-exist") is False


def test_create_topic_is_immediately_pickable_and_persisted(tmp_path):
    source = JsonFileTopicSource(tmp_path)

    topic_id = source.create_topic("A walk-and-talk idea", "Thoughts on X", "instant-idea")

    assert topic_id.startswith("instant-a-walk-and-talk-idea-")
    picked = source.pick_topic(category="instant-idea")
    assert picked is not None
    assert picked.topic_id == topic_id
    assert picked.source_type == "instant_idea"

    on_disk = json.loads((tmp_path / f"{topic_id}.json").read_text(encoding="utf-8"))
    assert on_disk["summary_overview"] == "Thoughts on X"


def test_create_topic_avoids_collisions_for_same_title(tmp_path):
    source = JsonFileTopicSource(tmp_path)
    first = source.create_topic("Same title", "summary 1", "instant-idea")
    second = source.create_topic("Same title", "summary 2", "instant-idea")
    assert first != second
