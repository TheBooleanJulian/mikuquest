"""A user must only be able to read or change their own quests.

Needs a scratch Postgres database, because the checks live in the SQL:

    TEST_DATABASE_URL=postgres://postgres@127.0.0.1:5432/mikuquest_test python -m pytest

The quests in that database are deleted between tests, so never point it at real data.
"""
import asyncio
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
if not TEST_DATABASE_URL:
    pytest.skip("TEST_DATABASE_URL is not set", allow_module_level=True)
if "test" not in TEST_DATABASE_URL.rsplit("/", 1)[-1]:
    pytest.exit("TEST_DATABASE_URL must name a database with 'test' in its name", returncode=2)

os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["SESSION_SECRET"] = "test-only-secret"
os.environ["WEB_BASE_URL"] = "http://testserver"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

import database as db  # noqa: E402
import handlers  # noqa: E402
from web.app import app  # noqa: E402
from web.auth import SESSION_COOKIE, create_session_value  # noqa: E402

OWNER, OTHER = 1001, 2002
SECRET = "Owner private quest"


@pytest.fixture(autouse=True)
def clean_db():
    db.init_db()
    with db.get_db() as conn:
        conn.cursor().execute(
            "TRUNCATE quests, shares, pomodoro_sessions, daily_goals, quest_messages, player"
        )


@pytest.fixture
def quest():
    return db.add_quest(OWNER, SECRET, priority="low", tag="#misc")["id"]


def client(chat_id):
    c = TestClient(app, follow_redirects=False)
    c.cookies.set(SESSION_COOKIE, create_session_value(chat_id))
    return c


def rows(sql, *params):
    with db.get_db() as conn:
        cur = conn.cursor()
        cur.execute(sql, params)
        return [dict(r) for r in cur.fetchall()]


def row(quest_id):
    return rows("SELECT * FROM quests WHERE id = %s", quest_id)[0]


def command(func, chat_id, *args):
    """Run a Telegram command and return everything the bot replied."""
    message = SimpleNamespace(reply_text=AsyncMock(return_value=SimpleNamespace(message_id=1)))
    update = SimpleNamespace(message=message, effective_chat=SimpleNamespace(id=chat_id))
    asyncio.run(func(update, SimpleNamespace(args=[str(a) for a in args])))
    return str(message.reply_text.call_args_list)


def tap(chat_id, data):
    """Press an inline button and return everything the bot showed."""
    message = SimpleNamespace(reply_text=AsyncMock(return_value=SimpleNamespace(message_id=1)))
    query = SimpleNamespace(data=data, answer=AsyncMock(), edit_message_text=AsyncMock(), message=message)
    update = SimpleNamespace(callback_query=query, effective_chat=SimpleNamespace(id=chat_id))
    asyncio.run(handlers.callback_handler(update, SimpleNamespace(args=[])))
    return str(query.edit_message_text.call_args_list) + str(message.reply_text.call_args_list)


# ── Someone else's quest: nothing may change or be shown ─────────────────────

@pytest.mark.parametrize("action", ["done", "begin", "drop", "note", "pull-backlog"])
def test_web_cannot_change_another_users_quest(quest, action):
    before = row(quest)
    client(OTHER).post(f"/app/quest/{quest}/{action}", data={"note": "intruder"})
    assert row(quest) == before


def test_web_done_gives_no_reward_for_another_users_quest(quest):
    client(OTHER).post(f"/app/quest/{quest}/done")
    assert db.get_or_create_player(OTHER)["total_xp"] == 0


def test_web_cannot_share_another_users_quest(quest):
    r = client(OTHER).post("/app/share", data={"kind": "quest", "quest_id": quest})
    assert r.status_code == 404
    assert rows("SELECT * FROM shares") == []


def test_existing_share_of_another_users_quest_stops_working(quest):
    with db.get_db() as conn:
        conn.cursor().execute(
            "INSERT INTO shares (token, chat_id, kind, quest_id, created_at) "
            "VALUES ('old-link', %s, 'quest', %s, '2026-01-01')", (OTHER, quest))
    r = TestClient(app).get("/s/old-link")
    assert r.status_code == 404
    assert SECRET not in r.text


def test_web_focus_session_does_not_link_another_users_quest(quest):
    client(OTHER).post("/app/pomo/start", data={"quest_id": quest, "duration": 25})
    sessions = rows("SELECT * FROM pomodoro_sessions")
    assert [s["quest_id"] for s in sessions] == [None]


@pytest.mark.parametrize("func,extra", [
    (handlers.begin_command, []), (handlers.drop_command, []),
    (handlers.done_command, []), (handlers.note_command, ["intruder"]),
    (handlers.pomo_command, []),
])
def test_telegram_command_cannot_touch_another_users_quest(quest, func, extra):
    before = row(quest)
    reply = command(func, OTHER, quest, *extra)
    assert row(quest) == before
    assert SECRET not in reply


@pytest.mark.parametrize("data", [
    "quest:{}", "done:{}", "start:{}", "drop_confirm:{}", "drop:{}", "prio:critical:{}", "goal:set:{}",
])
def test_telegram_button_cannot_touch_another_users_quest(quest, data):
    before = row(quest)
    shown = tap(OTHER, data.format(quest))
    assert row(quest) == before
    assert SECRET not in shown


def test_telegram_share_button_refuses_another_users_quest(quest):
    assert "/s/" not in tap(OTHER, f"share:quest:{quest}")
    assert rows("SELECT * FROM shares") == []


# ── Your own quest: everything still works ───────────────────────────────────

@pytest.mark.parametrize("action,status", [("done", "done"), ("begin", "in_progress"), ("drop", "dropped")])
def test_web_owner_can_change_status(quest, action, status):
    assert client(OWNER).post(f"/app/quest/{quest}/{action}").status_code == 303
    assert row(quest)["status"] == status


def test_web_owner_can_add_note_and_pull_from_backlog(quest):
    client(OWNER).post(f"/app/quest/{quest}/note", data={"note": "my note"})
    assert "my note" in row(quest)["notes"]
    with db.get_db() as conn:
        conn.cursor().execute("UPDATE quests SET status = 'backlog' WHERE id = %s", (quest,))
    client(OWNER).post(f"/app/quest/{quest}/pull-backlog")
    assert row(quest)["status"] == "todo"


def test_owner_can_share_quest_publicly(quest):
    r = client(OWNER).post("/app/share", data={"kind": "quest", "quest_id": quest})
    token = r.headers["location"].split("shared=")[1]
    page = TestClient(app).get(f"/s/{token}")
    assert page.status_code == 200
    assert SECRET in page.text


def test_owner_can_share_board():
    r = client(OWNER).post("/app/share", data={"kind": "board"})
    assert r.status_code == 303


def test_owner_focus_session_keeps_quest(quest):
    client(OWNER).post("/app/pomo/start", data={"quest_id": quest, "duration": 25})
    assert rows("SELECT * FROM pomodoro_sessions")[0]["quest_id"] == quest
    assert SECRET in command(handlers.pomo_command, OWNER, quest)


@pytest.mark.parametrize("func,extra,field,value", [
    (handlers.begin_command, [], "status", "in_progress"),
    (handlers.drop_command, [], "status", "dropped"),
    (handlers.done_command, [], "status", "done"),
    (handlers.note_command, ["mine"], "notes", "mine"),
])
def test_telegram_owner_commands_work(quest, func, extra, field, value):
    command(func, OWNER, quest, *extra)
    assert value in row(quest)[field]


@pytest.mark.parametrize("data,field,value", [
    ("done:{}", "status", "done"), ("start:{}", "status", "in_progress"),
    ("drop:{}", "status", "dropped"), ("prio:critical:{}", "priority", "critical"),
])
def test_telegram_owner_buttons_work(quest, data, field, value):
    shown = tap(OWNER, data.format(quest))
    assert row(quest)[field] == value
    assert SECRET in shown


def test_telegram_owner_can_open_quest_card(quest):
    assert SECRET in tap(OWNER, f"quest:{quest}")


def test_telegram_owner_share_button_works(quest):
    assert "http://testserver/s/" in tap(OWNER, f"share:quest:{quest}")
