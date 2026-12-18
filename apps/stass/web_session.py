"""Browser pairing and origin-bound sessions."""
from contextlib import closing, contextmanager
from dataclasses import dataclass
import hashlib
import math
import secrets
import sqlite3
import threading
import time


LEGACY_SESSION_SECONDS = 12 * 3600
MAX_CODES = 10
MAX_SESSIONS = 100


@dataclass
class PairCode:
    digest: str
    origin: str
    expires: float
    active: bool = True
    username: str = ''

    def view(self, ident, now, wall_now):
        remaining = max(0, math.ceil(self.expires - now))
        return {'id': ident, 'origin': self.origin, 'expiresIn': remaining,
                'expiresAt': wall_now + remaining, 'active': self.active,
                'username': self.username, 'reusable': False}


class WebSessions:
    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        self.codes = {}
        self.sessions = {}
        self.attempts = {}
        with closing(self.connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS codes (
                    id TEXT PRIMARY KEY, digest TEXT UNIQUE NOT NULL, origin TEXT NOT NULL,
                    username TEXT NOT NULL, issued INTEGER NOT NULL, expires INTEGER NOT NULL,
                    active INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    digest TEXT PRIMARY KEY, code_id TEXT NOT NULL REFERENCES codes(id) ON DELETE CASCADE,
                    expires INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS login_tickets (
                    digest TEXT PRIMARY KEY, code_id TEXT NOT NULL REFERENCES codes(id) ON DELETE CASCADE,
                    sender TEXT NOT NULL, expires INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS workspace_tokens (
                    digest TEXT PRIMARY KEY, code_id TEXT UNIQUE REFERENCES codes(id) ON DELETE CASCADE);
                CREATE INDEX IF NOT EXISTS sessions_by_code ON sessions(code_id);
            """)

    def connect(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys = ON')
        return db

    @contextmanager
    def change(self):
        with self.lock, closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            yield db

    @staticmethod
    def key(value):
        return hashlib.sha256(value.encode()).hexdigest()

    @staticmethod
    def ttl(seconds):
        if type(seconds) is not int or not 60 <= seconds <= 3600:
            raise ValueError('配对码有效时间须为 60–3600 秒')
        return seconds

    @staticmethod
    def duration_seconds(duration):
        units = {'hour': (3600, 720), 'day': (86400, 30), 'month': (30 * 86400, 12)}
        if isinstance(duration, dict):
            amount, unit = duration.get('amount'), duration.get('unit')
            if type(amount) is int and isinstance(unit, str) and unit in units:
                seconds, limit = units[unit]
                if 1 <= amount <= limit:
                    return amount * seconds
        raise ValueError('有效期须为 1–720 小时、1–30 天或 1–12 个月')

    @staticmethod
    def reusable_view(row, now):
        return {'id': row['id'], 'origin': row['origin'], 'username': row['username'],
                'expiresAt': row['expires'], 'expiresIn': row['expires'] - now,
                'active': bool(row['active']), 'reusable': True}

    def prune_codes(self, db, now, wall_now):
        self.codes = {key: entry for key, entry in self.codes.items() if entry.expires > now}
        db.execute('DELETE FROM codes WHERE expires <= ?', (wall_now,))

    def check_capacity(self, db):
        active = db.execute('SELECT COUNT(*) FROM codes WHERE active = 1').fetchone()[0]
        if len(self.codes) + active >= MAX_CODES:
            raise ValueError('有效配对码已达上限，请停用不再使用的局域网配对码')

    def workspace_client(self, token, origin):
        with closing(self.connect()) as db:
            row = db.execute("SELECT id FROM workspace_tokens t JOIN codes c ON c.id=t.code_id "
                             "WHERE t.digest=? AND c.origin=? AND active=1 AND expires>?",
                             (self.key(token), origin, int(time.time()))).fetchone()
            return "workspace-" + row[0] if row else None

    def share(self, origin, date, previous=None, renew=False):
        import datetime as dt
        day = dt.date.fromisoformat(str(date))
        if not 0 <= (day - dt.date.today()).days < 360:
            raise ValueError("请选择今天起 360 天内的日期")
        expires = int(dt.datetime.combine(day + dt.timedelta(days=1), dt.time()).timestamp())
        now = int(time.time())
        with self.change() as db:
            self.prune_codes(db, time.monotonic(), now)
            row = db.execute("SELECT * FROM codes WHERE id IN (SELECT code_id FROM workspace_tokens) "
                             "AND origin=? AND active=1", (origin,)).fetchone()
            if row and row["id"] != previous and not renew:
                raise ValueError("已有本机分享，请重新生成")
            if row and not renew:
                db.execute("UPDATE codes SET expires=? WHERE id=?", (expires, row["id"]))
                return {"id": row["id"], "expiresAt": expires}
            if row:
                db.execute("DELETE FROM codes WHERE id=?", (row["id"],))
            self.check_capacity(db)
            code, ident = secrets.token_urlsafe(24), secrets.token_hex(8)
            db.execute("INSERT INTO codes VALUES (?,?,?,?,?,?,1)",
                       (ident, self.key(code), origin, "本机分享 · 网页和 AI", now, expires))
            token = "ws-" + self.key("STASS-MCP:" + code)
            db.execute("INSERT INTO workspace_tokens VALUES (?,?)", (self.key(token), ident))
            return {"id": ident, "code": code, "expiresAt": expires}

    def issue(self, origin, seconds=300, *, username=None, duration=None):
        named = duration is not None or username is not None
        if named:
            if not isinstance(username, str) or not 1 <= len(username.strip()) <= 64:
                raise ValueError('请输入 1–64 个字符的名称')
            seconds = self.duration_seconds(duration)
        else:
            seconds = self.ttl(seconds)
        username = (username or '').strip()
        code = secrets.token_urlsafe(18)
        ident = secrets.token_hex(8)
        digest = self.key(code)
        with self.change() as db:
            now = time.monotonic()
            wall_now = int(time.time())
            self.prune_codes(db, now, wall_now)
            self.check_capacity(db)
            if named and origin.startswith('http://'):
                row = db.execute(
                    'INSERT INTO codes VALUES (?, ?, ?, ?, ?, ?, 1) RETURNING *',
                    (ident, digest, origin, username, wall_now, wall_now + seconds),
                ).fetchone()
                return {**self.reusable_view(row, wall_now), 'code': code}
            entry = PairCode(digest, origin, now + seconds, username=username)
            self.codes[ident] = entry
            return {**entry.view(ident, now, wall_now), 'code': code}

    def list_codes(self):
        with self.lock, closing(self.connect()) as db:
            now = time.monotonic()
            wall_now = int(time.time())
            legacy = [entry.view(key, now, wall_now) for key, entry in self.codes.items() if entry.expires > now]
            rows = db.execute('SELECT * FROM codes WHERE expires > ? ORDER BY issued, id', (wall_now,))
            return legacy + [self.reusable_view(row, wall_now) for row in rows]

    def update(self, ident, active, seconds=None, *, duration=None):
        if type(active) is not bool:
            raise ValueError('配对码激活状态必须为布尔值')
        if duration is not None:
            seconds = self.duration_seconds(duration)
        elif seconds is not None:
            seconds = self.ttl(seconds)
        with self.change() as db:
            now = time.monotonic()
            wall_now = int(time.time())
            row = db.execute('SELECT * FROM codes WHERE id = ? AND expires > ?', (ident, wall_now)).fetchone()
            if row:
                expires = row['expires'] if seconds is None else row['issued'] + seconds
                if expires <= wall_now:
                    raise ValueError('按原签发时间计算，新有效期已经结束')
                if active and not row['active']:
                    self.prune_codes(db, now, wall_now)
                    self.check_capacity(db)
                row = db.execute('UPDATE codes SET active = ?, expires = ? WHERE id = ? RETURNING *',
                                 (active, expires, ident)).fetchone()
                if not active:
                    db.execute('DELETE FROM sessions WHERE code_id = ?', (ident,))
                    db.execute('DELETE FROM login_tickets WHERE code_id = ?', (ident,))
                return self.reusable_view(row, wall_now)

            entry = self.codes.get(ident)
            if not entry or entry.expires <= now:
                raise ValueError('配对码已使用、已过期或不存在')
            entry.active = active
            if seconds is not None:
                entry.expires = now + seconds
            return entry.view(ident, now, wall_now)

    def check_attempt(self, peer, now):
        self.attempts = {key: entry for key, entry in self.attempts.items() if entry[1] > now}
        count, until = self.attempts.get(peer, (0, now + 60))
        if count >= 10:
            raise ValueError('一分钟内配对次数过多，请稍后再试')
        self.attempts[peer] = (count + 1, until)

    def check_session_capacity(self, db, now, wall_now):
        self.sessions = {key: entry for key, entry in self.sessions.items() if entry[0] > now}
        db.execute('DELETE FROM codes WHERE expires <= ?', (wall_now,))
        db.execute('DELETE FROM sessions WHERE expires <= ?', (wall_now,))
        persistent_count = db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0]
        if len(self.sessions) + persistent_count >= MAX_SESSIONS:
            raise ValueError('有效浏览器会话已达上限')

    def issue_ticket(self, code, peer, origin, bridge):
        with self.change() as db:
            self.check_attempt(peer, time.monotonic())
            now = int(time.time())
            row = db.execute('SELECT id, active, expires FROM codes WHERE digest = ? AND origin = ?',
                             (self.key(code), origin)).fetchone()
            if not row:
                raise ValueError('此地址的命名局域网配对码无效，请更新已保存的配对码')
            if not row['active']:
                raise ValueError('配对码已停用，请联系工作台管理员')
            if row['expires'] <= now:
                raise ValueError('配对码已到期，请更新已保存的配对码')
            db.execute('DELETE FROM login_tickets WHERE expires <= ?', (now,))
            ticket = secrets.token_urlsafe(32)
            db.execute('INSERT INTO login_tickets VALUES (?, ?, ?, ?)',
                       (self.key(ticket), row['id'], bridge, min(row['expires'], now + 60)))
            return ticket

    def use_ticket(self, ticket, sender, origin, *, browser_token=None):
        # A loopback POST brings the browser to the LAN origin. Only the second,
        # same-origin POST receives its Strict cookie and can reuse that session.
        with self.change() as db:
            now = int(time.time())
            digest = self.key(ticket)
            row = db.execute("""
                SELECT codes.id, codes.expires FROM login_tickets JOIN codes ON codes.id = login_tickets.code_id
                WHERE login_tickets.digest = ? AND sender = ? AND login_tickets.expires > ?
                  AND codes.origin = ? AND codes.active = 1 AND codes.expires > ?
            """, (digest, sender, now, origin, now)).fetchone()
            if not row:
                raise ValueError('登录票据已失效，请从启动器重新打开局域网工作台')
            if browser_token is None:
                next_ticket = secrets.token_urlsafe(32)
                db.execute('UPDATE login_tickets SET digest = ?, sender = ? WHERE digest = ?',
                           (self.key(next_ticket), origin, digest))
                return next_ticket
            db.execute('DELETE FROM login_tickets WHERE digest = ?', (digest,))
            reuse = db.execute('UPDATE sessions SET expires = ? WHERE digest = ? AND code_id = ? AND expires > ?',
                               (row['expires'], self.key(browser_token), row['id'], now))
            if not reuse.rowcount:
                self.check_session_capacity(db, time.monotonic(), now)
                browser_token = secrets.token_urlsafe(48)
                db.execute('INSERT INTO sessions VALUES (?, ?, ?)', (self.key(browser_token), row['id'], row['expires']))
            return browser_token, row['expires'] - now

    def exchange(self, code, peer, origin):
        with self.change() as db:
            now = time.monotonic()
            wall_now = int(time.time())
            self.check_attempt(peer, now)
            digest = self.key(code)
            row = db.execute('SELECT id, expires FROM codes WHERE digest = ? AND origin = ? AND active = 1 AND expires > ?',
                             (digest, origin, wall_now)).fetchone()
            ident = next((key for key, entry in self.codes.items() if entry.digest == digest
                          and entry.origin == origin and entry.active and entry.expires > now), None)
            if row is None and ident is None:
                raise ValueError('配对码无效、未激活、已过期或不属于此访问地址')
            self.check_session_capacity(db, now, wall_now)
            token = secrets.token_urlsafe(48)
            token_digest = self.key(token)
            if row:
                db.execute('INSERT INTO sessions VALUES (?, ?, ?)', (token_digest, row['id'], row['expires']))
                return token, row['expires'] - wall_now
            del self.codes[ident]
            self.sessions[token_digest] = (now + LEGACY_SESSION_SECONDS, origin)
            return token, LEGACY_SESSION_SECONDS

    def valid(self, token, origin):
        digest = self.key(token)
        with self.lock:
            legacy = self.sessions.get(digest)
            if legacy:
                return legacy[1] == origin and legacy[0] > time.monotonic()
        now = int(time.time())
        with closing(self.connect()) as db:
            return db.execute("""
                SELECT 1 FROM sessions JOIN codes ON codes.id = sessions.code_id
                WHERE sessions.digest = ? AND codes.origin = ? AND codes.active = 1
                  AND sessions.expires > ? AND codes.expires > ?
            """, (digest, origin, now, now)).fetchone() is not None

    def revoke(self, token):
        digest = self.key(token)
        with self.change() as db:
            self.sessions.pop(digest, None)
            db.execute('DELETE FROM sessions WHERE digest = ?', (digest,))
