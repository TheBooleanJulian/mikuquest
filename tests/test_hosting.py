"""What the Cloudflare container relies on: connections the server closed, the connection limit and the health check.

Shares the scratch database rules of test_quest_ownership.py.
"""
import os
from concurrent.futures import ThreadPoolExecutor

import psycopg2
import pytest

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
if not TEST_DATABASE_URL:
    pytest.skip("TEST_DATABASE_URL is not set", allow_module_level=True)

from test_quest_ownership import OWNER, client, clean_db, db, quest  # noqa: E402,F401


def kill_app_connections():
    admin = psycopg2.connect(TEST_DATABASE_URL)
    admin.autocommit = True
    admin.cursor().execute(
        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = current_database() AND pid <> pg_backend_pid()"
    )
    admin.close()


def test_recovers_after_the_server_closes_connections(quest):
    kill_app_connections()
    assert db.get_quest(OWNER, quest)["id"] == quest


def test_many_callers_share_a_few_connections(quest):
    with ThreadPoolExecutor(20) as pool:
        found = list(pool.map(lambda _: db.get_quest(OWNER, quest)["id"], range(100)))
    assert found == [quest] * 100
    assert len(db._pool._used) == 0
    assert len(db._pool._pool) <= db.MAX_CONNECTIONS


def test_a_failed_query_does_not_leak_its_connection(quest):
    for _ in range(db.MAX_CONNECTIONS * 2):
        with pytest.raises(psycopg2.Error):
            with db.get_db() as conn:
                conn.cursor().execute("SELECT nope")
    assert db.get_quest(OWNER, quest)


def test_managed_database_is_left_alone(monkeypatch):
    monkeypatch.setenv("DB_MANAGED", "1")
    with db.get_db() as conn:
        conn.cursor().execute("DELETE FROM cosmetics")
    db.init_db()
    with db.get_db() as conn:
        cur = conn.cursor()
        cur.execute("SELECT count(*) AS n FROM cosmetics")
        assert cur.fetchone()["n"] == 0


def test_health_check(monkeypatch):
    assert client(OWNER).get("/healthz").json() == {"status": "pass"}
    monkeypatch.setattr(db, "ping", lambda: 1 / 0)
    assert client(OWNER).get("/healthz").status_code == 503


@pytest.mark.skipif(os.name == "nt", reason="the pages use date formats Windows does not have")
def test_every_page_loads(quest):
    for page in ("/app", "/app/week", "/app/backlog", "/app/inventory", "/app/shop"):
        assert client(OWNER).get(page).status_code == 200, page
