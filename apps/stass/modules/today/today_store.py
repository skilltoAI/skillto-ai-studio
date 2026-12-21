"""Instance-owned SQLite storage for Today."""
from contextlib import closing, contextmanager
import json
import sqlite3


SCHEMA = (
    """CREATE TABLE members (
        id TEXT PRIMARY KEY, email_key TEXT UNIQUE NOT NULL, active INTEGER NOT NULL,
        revision INTEGER NOT NULL, body TEXT NOT NULL
    )""",
    """CREATE TABLE items (
        id TEXT PRIMARY KEY, stage TEXT NOT NULL, rank TEXT NOT NULL,
        assignee_id TEXT REFERENCES members(id), deleted_at TEXT,
        revision INTEGER NOT NULL, body TEXT NOT NULL
    )""",
    "CREATE INDEX items_order ON items(stage, deleted_at, rank, id)",
    "CREATE INDEX items_assignee ON items(assignee_id)",
    """CREATE TABLE item_history (
        position INTEGER PRIMARY KEY, item_id TEXT NOT NULL REFERENCES items(id),
        body TEXT NOT NULL
    )""",
    "CREATE INDEX item_timeline ON item_history(item_id, position DESC)",
    """CREATE TABLE events (
        id TEXT PRIMARY KEY, item_id TEXT REFERENCES items(id), start_at TEXT NOT NULL,
        end_at TEXT NOT NULL, revision INTEGER NOT NULL, body TEXT NOT NULL
    )""",
    "CREATE INDEX events_time ON events(start_at, end_at)",
    """CREATE TABLE event_members (
        event_id TEXT REFERENCES events(id) ON DELETE CASCADE,
        member_id TEXT REFERENCES members(id), PRIMARY KEY(event_id, member_id)
    )""",
    "CREATE INDEX event_members_member ON event_members(member_id)",
    "CREATE TABLE settings (id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL)",
)

REPORTS_SCHEMA = """CREATE TABLE IF NOT EXISTS reports (
    kind TEXT NOT NULL CHECK(kind IN ('daily', 'weekly')),
    member_id TEXT NOT NULL REFERENCES members(id),
    period TEXT NOT NULL, body TEXT NOT NULL,
    PRIMARY KEY(kind, period, member_id)
)"""


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def read(row):
    return json.loads(row["body"]) if row else None


class TodayStore:
    def __init__(self, path):
        self.path = path
        with closing(self.connect()) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("BEGIN IMMEDIATE")
            with db:
                version = db.execute("PRAGMA user_version").fetchone()[0]
                if version == 0:
                    for statement in SCHEMA:
                        db.execute(statement)
                    db.execute("PRAGMA user_version=1")
                elif version != 1:
                    raise RuntimeError("Unsupported Today database version")
                # This extension leaves the original tables readable by v1 services.
                db.execute(REPORTS_SCHEMA)
                db.execute("CREATE INDEX IF NOT EXISTS reports_member ON reports(member_id)")

    def connect(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    @contextmanager
    def transaction(self, *, write=False, preview=False):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
            if preview:
                db.rollback()

    @staticmethod
    def save_item(db, item):
        db.execute(
            """INSERT INTO items VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET stage=excluded.stage, rank=excluded.rank,
            assignee_id=excluded.assignee_id, deleted_at=excluded.deleted_at,
            revision=excluded.revision, body=excluded.body""",
            (item["id"], item["stage"], item["rank"], item["assigneeId"], item["deletedAt"],
             item["revision"], encode(item)),
        )

    @staticmethod
    def save_event(db, event):
        db.execute(
            """INSERT INTO events VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET item_id=excluded.item_id, start_at=excluded.start_at,
            end_at=excluded.end_at, revision=excluded.revision, body=excluded.body""",
            (event["id"], event["itemId"], event["start"], event["end"], event["revision"], encode(event)),
        )
        db.execute("DELETE FROM event_members WHERE event_id=?", (event["id"],))
        db.executemany("INSERT INTO event_members VALUES (?, ?)",
                       ((event["id"], member) for member in event["memberIds"]))

    @staticmethod
    def save_member(db, member):
        db.execute(
            """INSERT INTO members VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET email_key=excluded.email_key, active=excluded.active,
            revision=excluded.revision, body=excluded.body""",
            (member["id"], member["email"].casefold(), member["active"], member["revision"], encode(member)),
        )

    @staticmethod
    def save_report(db, report):
        db.execute(
            """INSERT INTO reports(kind, member_id, period, body) VALUES (?, ?, ?, ?)
            ON CONFLICT(kind, period, member_id) DO UPDATE SET body=excluded.body""",
            (report["kind"], report["memberId"], report["date"], encode(report)),
        )
