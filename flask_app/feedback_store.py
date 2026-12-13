"""Durable feedback and disposable abuse state share one SQLite transaction."""

import sqlite3
import time
from contextlib import closing, contextmanager

from .paths import symlink_free

PAGE_SIZE = 50
WINDOW = 3600
LIMITS = {"submit": (3, 60), "vote": (20, 300)}


@contextmanager
def transaction(directory, *, write=False):
    records = directory / "feedback.sqlite3"
    abuse = directory / "feedback-abuse.sqlite3"
    for database in (records, abuse):
        for path in (database, database.with_name(database.name + "-journal")):
            if not symlink_free(path) or (path.exists() and not path.is_file()):
                raise ValueError("Invalid feedback database path")
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(sqlite3.connect(records, timeout=2)) as connection:
        connection.row_factory = sqlite3.Row
        # Rollback journals allow an atomic commit across attached databases.
        if write:
            connection.execute("ATTACH DATABASE ? AS abuse", (str(abuse),))
            for schema in ("main", "abuse"):
                mode = connection.execute(f"PRAGMA {schema}.journal_mode").fetchone()[0]
                if mode != "delete":
                    raise ValueError("Feedback databases require DELETE journal mode")
            connection.execute("PRAGMA abuse.secure_delete = ON")
        with connection:
            connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            connection.execute("""
                CREATE TABLE IF NOT EXISTS requests (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL,
                    state TEXT NOT NULL DEFAULT 'pending',
                    votes INTEGER NOT NULL DEFAULT 0
                )
            """)
            if write:
                connection.execute("""
                    CREATE TABLE IF NOT EXISTS abuse.writes (
                        action TEXT NOT NULL,
                        actor TEXT NOT NULL,
                        duplicate_key TEXT NOT NULL,
                        expires INTEGER NOT NULL
                    )
                """)
                prune(connection, int(time.time()))
            yield connection


def prune(connection, now):
    connection.execute("DELETE FROM abuse.writes WHERE expires <= ?", (now,))


def list_requests(connection, after, *, public):
    return connection.execute(
        """
        SELECT id, title, description, state, votes FROM requests
        WHERE id > ? AND (NOT ? OR state = 'published')
        ORDER BY id LIMIT ?
        """,
        (after, public, PAGE_SIZE + 1),
    ).fetchall()


def record_write(connection, action, actor, duplicate_key, now):
    total, by_actor, duplicates = connection.execute(
        """
        SELECT COUNT(*), COUNT(CASE WHEN actor = ? THEN 1 END),
               COUNT(CASE WHEN duplicate_key = ? THEN 1 END)
        FROM abuse.writes WHERE action = ? AND expires > ?
        """,
        (actor, duplicate_key, action, now),
    ).fetchone()
    actor_limit, total_limit = LIMITS[action]
    if duplicates:
        return 409
    if by_actor >= actor_limit or total >= total_limit:
        return 429
    connection.execute(
        "INSERT INTO abuse.writes VALUES (?, ?, ?, ?)",
        (action, actor, duplicate_key, now + WINDOW),
    )
    return None
