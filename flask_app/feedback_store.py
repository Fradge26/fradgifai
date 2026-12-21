"""Durable feedback and disposable abuse state share one SQLite transaction."""

import sqlite3
import time
from contextlib import closing, contextmanager
from datetime import UTC, datetime

from .paths import symlink_free

PAGE_SIZE = 50
WINDOW = 3600
LIMITS = {"submit": (3, 60), "vote": (20, 300)}
STATUSES = ("pending", "approved", "rejected", "implemented")
CONTENT_STATUSES = ("pending", "approved", "rejected", "fulfilled")
VOTABLE_STATUSES = ("pending", "approved")
LIFECYCLE_COLUMNS = {
    "category": "TEXT NOT NULL DEFAULT 'feature'",
    "metadata": "TEXT NOT NULL DEFAULT '{}'",
    "status": "TEXT NOT NULL DEFAULT 'pending'",
    "submitted_at": "TEXT",
    "completed_at": "TEXT",
    "owner_response": "TEXT",
    "github_issue": "INTEGER",
}


def utc_timestamp():
    return datetime.fromtimestamp(time.time(), UTC).isoformat()


def request_columns(connection):
    columns = connection.execute("PRAGMA main.table_info(requests)")
    return {row["name"] for row in columns}


def migrate_requests(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            state TEXT NOT NULL DEFAULT 'pending',
            votes INTEGER NOT NULL DEFAULT 0
        )
    """)
    columns = request_columns(connection)
    for name, definition in LIFECYCLE_COLUMNS.items():
        if name not in columns:
            connection.execute(f"ALTER TABLE requests ADD COLUMN {name} {definition}")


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
        # Serialize schema creation and upgrades, including on first read.
        needs_migration = not LIFECYCLE_COLUMNS.keys() <= request_columns(connection)
        with connection:
            connection.execute(
                "BEGIN IMMEDIATE" if write or needs_migration else "BEGIN"
            )
            if needs_migration:
                migrate_requests(connection)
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
        SELECT id, title, description, state, votes, status, submitted_at,
               completed_at, owner_response, github_issue, category, metadata FROM requests
        WHERE id > ? AND (NOT ? OR (state = 'published' AND category = 'feature'))
        ORDER BY id LIMIT ?
        """,
        (after, public, PAGE_SIZE + 1),
    ).fetchall()


def has_public_requests(connection):
    row = connection.execute(
        "SELECT 1 FROM requests WHERE state = 'published' AND category='feature' LIMIT 1"
    ).fetchone()
    return row is not None


def request_page(
    connection,
    status,
    sort,
    page,
    *,
    focus=None,
    section="features",
    category="all",
    q="",
    state="all",
):
    visible = """
        (? = 'all' OR status = ?) AND (? = 'all' OR category = ?)
        AND (? = 'all' OR state = ?)
        AND (? = '' OR instr(lower(title || ' ' || description), lower(?))
             OR EXISTS (SELECT 1 FROM json_each(metadata) WHERE instr(lower(value), lower(?))))
    """
    filters = (status, status, category, category, state, state, q, q, q)
    if section != "owner":
        visible += " AND state = 'published'"
        visible += (
            " AND category = 'feature'"
            if section == "features"
            else " AND category != 'feature'"
        )
    order = "submitted_at DESC, id DESC"
    if sort == "votes":
        order = "votes DESC, " + order

    if focus is not None:
        position = connection.execute(
            f"""
            SELECT position FROM (
                SELECT id, ROW_NUMBER() OVER (ORDER BY {order}) AS position
                FROM requests WHERE {visible}
            ) WHERE id = ?
            """,
            (*filters, focus),
        ).fetchone()
        if position is None:
            return None, page
        page = (position["position"] - 1) // PAGE_SIZE + 1
    rows = connection.execute(
        f"""
        SELECT id, title, description, votes, status, submitted_at,
               completed_at, owner_response, github_issue, category, metadata, state
        FROM requests WHERE {visible} ORDER BY {order} LIMIT ? OFFSET ?
        """,
        (*filters, PAGE_SIZE + 1, (page - 1) * PAGE_SIZE),
    ).fetchall()
    return rows, page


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
