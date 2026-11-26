import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from server.review_store import REVIEW_INTERVALS_DAYS, SqliteReviewStore  # noqa: E402


def test_add_feedback_schedules_first_review_tomorrow(tmp_path):
    store = SqliteReviewStore(tmp_path / "review.db")
    card = store.add_feedback("topic-a", "I am agree", "I agree", "no 'am' with 'agree'")

    assert card.review_count == 0
    next_review = datetime.fromisoformat(card.next_review_at)
    expected = datetime.now(timezone.utc) + timedelta(days=REVIEW_INTERVALS_DAYS[0])
    assert abs((next_review - expected).total_seconds()) < 5


def test_get_due_only_returns_cards_whose_next_review_has_passed(tmp_path):
    store = SqliteReviewStore(tmp_path / "review.db")
    store.add_feedback("topic-a", "raw", "native", "explanation")

    assert store.get_due(now=datetime.now(timezone.utc)) == []  # due tomorrow, not yet

    far_future = datetime.now(timezone.utc) + timedelta(days=2)
    due = store.get_due(now=far_future)
    assert len(due) == 1
    assert due[0].raw_expression == "raw"


def test_get_due_advances_the_card_so_it_is_not_immediately_due_again(tmp_path):
    store = SqliteReviewStore(tmp_path / "review.db")
    store.add_feedback("topic-a", "raw", "native", "explanation")

    far_future = datetime.now(timezone.utc) + timedelta(days=2)
    first_due = store.get_due(now=far_future)
    assert len(first_due) == 1
    assert first_due[0].review_count == 1

    assert store.get_due(now=far_future) == []  # rescheduled further out already
