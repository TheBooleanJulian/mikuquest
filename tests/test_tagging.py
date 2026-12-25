"""Auto-tagging uses general words, so no database is needed."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import gcal  # noqa: E402
import handlers  # noqa: E402


@pytest.mark.parametrize("text,tag", [
    ("Prepare worksheet for tomorrow", "#upteach"),
    ("Message student about homework", "#upteach"),
    ("Edit client photos", "#accurova"),
    ("Fix the bot", "#thebooleanjulian"),
    ("Bring umbrella", "#misc"),
    ("Call Alex #upteach", "#upteach"),
])
def test_quest_tags(text, tag):
    assert handlers.infer_tag(text) == tag


@pytest.mark.parametrize("summary,tag", [
    ("Math lesson", "#upteach"), ("Student call", "#upteach"), ("Photo shoot", "#accurova"),
])
def test_calendar_tags(summary, tag):
    assert gcal.infer_tag_from_event(summary) == tag
