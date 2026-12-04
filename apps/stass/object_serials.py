"""Persistent object identities. Business data remains in each owning module."""
from contextlib import closing
from dataclasses import dataclass
import json
import re
import secrets
import sqlite3
import string

ALPHABET = string.ascii_uppercase + string.digits
SERIAL = re.compile(r"(?:STA[SP]P[A-Z0-9]{6}|STA[SP]R[A-Z0-9]{8})", re.ASCII)
RECORDS = {"row", "card"}


@dataclass(frozen=True)
class Reference:
    module: str
    kind: str
    identity: tuple[str, ...]

    def key(self):
        return json.dumps([self.module, self.kind, *self.identity], separators=(",", ":"))

    @classmethod
    def from_key(cls, key):
        module, kind, *identity = json.loads(key)
        return cls(module, kind, tuple(identity))

    def generate(self):
        suffix = self.kind in RECORDS
        return ("STASR" if suffix else "STASP") + "".join(
            secrets.choice(ALPHABET) for _ in range(8 if suffix else 6)
        )


class SerialRegistry:
    def __init__(self, root):
        self.path = root / "object-serials.sqlite3"
        with closing(self.connect()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS identities (object_key TEXT PRIMARY KEY, serial TEXT NOT NULL UNIQUE)")

    def connect(self):
        return sqlite3.connect(self.path, timeout=30)

    def allocate(self, references):
        keys = {reference.key(): reference for reference in references}
        result = {}
        if not keys:
            return result
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            for key, reference in keys.items():
                stored = db.execute("SELECT serial FROM identities WHERE object_key=?", (key,)).fetchone()
                if stored:
                    result[reference] = stored[0]
                    continue
                for _ in range(100):
                    serial = reference.generate()
                    cursor = db.execute("INSERT OR IGNORE INTO identities VALUES (?, ?)", (key, serial))
                    if cursor.rowcount:
                        result[reference] = serial
                        break
                else:
                    raise RuntimeError("Unable to allocate unique STASS serial")
        return result

    def lookup(self, serial):
        with closing(self.connect()) as db:
            row = db.execute("SELECT object_key FROM identities WHERE serial=?", (serial,)).fetchone()
        return Reference.from_key(row[0]) if row else None
