"""SQLite store for the STASS manuscript catalog, versions and append-only history."""
from contextlib import closing
import json
import sqlite3


FILENAME = 'rewrites.sqlite3'
SCHEMA = """
PRAGMA user_version = 2;
CREATE TABLE catalog (id INTEGER PRIMARY KEY CHECK (id = 1), payload TEXT NOT NULL);
CREATE TABLE manuscripts (
    id TEXT PRIMARY KEY, payload TEXT NOT NULL, active_version TEXT
);
CREATE TABLE versions (
    manuscript TEXT NOT NULL REFERENCES manuscripts(id) ON DELETE CASCADE,
    id TEXT NOT NULL, position INTEGER NOT NULL, payload TEXT NOT NULL,
    PRIMARY KEY (manuscript, id)
);
CREATE TABLE history (
    manuscript TEXT NOT NULL REFERENCES manuscripts(id) ON DELETE CASCADE,
    position INTEGER NOT NULL, payload TEXT NOT NULL,
    PRIMARY KEY (manuscript, position)
);
"""


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))


class RewriteStore:
    def __init__(self, path):
        self.path = path

    def connect(self, *, create=False):
        mode = 'rwc' if create else 'rw'
        conn = sqlite3.connect(self.path.as_uri() + '?mode=' + mode, uri=True)
        conn.execute('PRAGMA foreign_keys = ON')
        conn.execute('PRAGMA synchronous = FULL')
        return conn

    def start(self):
        with closing(self.connect()) as conn:
            if conn.execute('PRAGMA user_version').fetchone()[0] != 2:
                raise ValueError('Unsupported manuscript storage schema')
            if conn.execute('SELECT 1 FROM catalog WHERE id = 1').fetchone() is None:
                raise ValueError('Missing manuscript catalog')
            conn.execute('PRAGMA journal_mode = WAL').fetchone()

    def initialize(self, data):
        with closing(self.connect(create=True)) as conn:
            conn.executescript(SCHEMA)
            with conn:
                self._catalog(conn, data)
                for item in data['manuscripts']:
                    self._save_item(conn, item)

    def read(self, *, include_history=True):
        with closing(self.connect()) as conn:
            conn.execute('BEGIN')
            data = json.loads(conn.execute('SELECT payload FROM catalog WHERE id = 1').fetchone()[0])
            manuscripts = {}
            for key, payload, active in conn.execute('SELECT id,payload,active_version FROM manuscripts ORDER BY rowid'):
                item = manuscripts[key] = json.loads(payload)
                if active is not None:
                    item['activeTranscriptVersionId'] = json.loads(active)
                if 'transcriptVersions' in item:
                    item['transcriptVersions'] = []
                if include_history and 'history' in item:
                    item['history'] = []
                else:
                    item.pop('history', None)
            for key, payload in conn.execute('SELECT manuscript,payload FROM versions ORDER BY manuscript,position'):
                manuscripts[key]['transcriptVersions'].append(json.loads(payload))
            if include_history:
                for key, payload in conn.execute('SELECT manuscript,payload FROM history ORDER BY manuscript,position'):
                    manuscripts[key].setdefault('history', []).append(json.loads(payload))
            return {**data, 'manuscripts': list(manuscripts.values())}

    def history(self, key):
        with closing(self.connect()) as conn:
            return [json.loads(row[0]) for row in conn.execute(
                'SELECT payload FROM history WHERE manuscript = ? ORDER BY position', (key,))]

    def page(self, key, before, size):
        with closing(self.connect()) as conn:
            conn.execute('BEGIN')
            if conn.execute('SELECT 1 FROM manuscripts WHERE id = ?', (key,)).fetchone() is None:
                raise ValueError('稿件不存在')
            if before is None:
                before = conn.execute(
                    'SELECT coalesce(max(position) + 1, 0) FROM history WHERE manuscript = ?', (key,)).fetchone()[0]
            rows = conn.execute(
                'SELECT position,payload FROM history WHERE manuscript = ? AND position < ? ORDER BY position DESC LIMIT ?',
                (key, min(before, 2**63-1), size)).fetchall()
            return {'entries': [json.loads(row[1]) for row in rows], 'nextBefore': (rows[-1][0] or None) if rows else None}

    def save_catalog(self, data):
        with closing(self.connect()) as conn, conn:
            self._catalog(conn, data)

    def save(self, item, action):
        if action == 'save_version' and not item['history']:
            return
        with closing(self.connect()) as conn, conn:
            if action == 'delete':
                conn.execute('DELETE FROM manuscripts WHERE id = ?', (item['id'],))
            elif action == 'select_version':
                active = encode(item['activeTranscriptVersionId'])
                conn.execute('UPDATE manuscripts SET active_version = ? WHERE id = ? AND active_version IS NOT ?',
                             (active, item['id'], active))
            else:
                self._save_item(conn, item)

    @staticmethod
    def _catalog(conn, data):
        conn.execute('''INSERT INTO catalog VALUES (1, ?) ON CONFLICT(id) DO UPDATE
                        SET payload = excluded.payload WHERE catalog.payload <> excluded.payload''',
                     (encode({key: value for key, value in data.items() if key != 'manuscripts'}),))

    @staticmethod
    def _save_item(conn, item):
        body = {key: (None if key in ('transcriptVersions', 'history') else value)
                for key, value in item.items() if key != 'activeTranscriptVersionId'}
        active = encode(item['activeTranscriptVersionId']) if 'activeTranscriptVersionId' in item else None
        conn.execute('''INSERT INTO manuscripts VALUES (?, ?, ?) ON CONFLICT(id) DO UPDATE
                        SET payload = excluded.payload, active_version = excluded.active_version
                        WHERE manuscripts.payload <> excluded.payload OR manuscripts.active_version IS NOT excluded.active_version''',
                     (item['id'], encode(body), active))
        conn.executemany('''INSERT INTO versions VALUES (?, ?, ?, ?) ON CONFLICT(manuscript,id) DO UPDATE
                            SET position = excluded.position, payload = excluded.payload
                            WHERE versions.position <> excluded.position OR versions.payload <> excluded.payload''',
                         ((item['id'], version['id'], index, encode(version))
                          for index, version in enumerate(item.get('transcriptVersions', []))))
        entries = item.get('history', [])
        if entries:
            start = conn.execute('SELECT coalesce(max(position) + 1, 0) FROM history WHERE manuscript = ?',
                                 (item['id'],)).fetchone()[0]
            conn.executemany('INSERT INTO history VALUES (?, ?, ?)',
                             ((item['id'], index, encode(entry)) for index, entry in enumerate(entries, start)))
