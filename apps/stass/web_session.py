"""One-time, origin-bound browser pairing codes."""
from dataclasses import dataclass
import hashlib
import secrets
import threading
import time


@dataclass
class PairCode:
    digest: str
    origin: str
    expires: float
    active: bool = True

    def view(self, ident, now):
        return {'id': ident, 'origin': self.origin, 'expiresIn': max(0, int(self.expires - now + .999)),
                'active': self.active}


class WebSessions:
    def __init__(self):
        self.lock = threading.Lock()
        self.codes = {}
        self.sessions = {}
        self.attempts = {}

    @staticmethod
    def key(value):
        return hashlib.sha256(value.encode()).hexdigest()

    @staticmethod
    def ttl(seconds):
        if type(seconds) is not int or not 60 <= seconds <= 3600:
            raise ValueError('配对码有效时间须为 60–3600 秒')
        return seconds

    def issue(self, origin, seconds=300):
        seconds = self.ttl(seconds)
        with self.lock:
            now = time.monotonic()
            self.codes = {k:v for k,v in self.codes.items() if v.expires > now}
            if len(self.codes) >= 10:
                raise ValueError('Too many outstanding pairing codes')
            code = secrets.token_urlsafe(18)
            ident = secrets.token_hex(8)
            entry = PairCode(self.key(code), origin, now + seconds)
            self.codes[ident] = entry
            return {**entry.view(ident, now), 'code': code}

    def list_codes(self):
        with self.lock:
            now = time.monotonic()
            return [v.view(k, now) for k, v in self.codes.items() if v.expires > now]

    def update(self, ident, active, seconds=None):
        if type(active) is not bool:
            raise ValueError('配对码激活状态必须为布尔值')
        if seconds is not None:
            seconds = self.ttl(seconds)
        with self.lock:
            now = time.monotonic()
            entry = self.codes.get(ident)
            if not entry or entry.expires <= now:
                raise ValueError('配对码已使用、已过期或不存在')
            entry.active = active
            if seconds is not None:
                entry.expires = now + seconds
            return entry.view(ident, now)

    def exchange(self, code, peer, origin):
        with self.lock:
            now = time.monotonic()
            self.attempts = {k:v for k,v in self.attempts.items() if v[1] > now}
            count, until = self.attempts.get(peer, (0, now+60))
            if count >= 10:
                raise ValueError('Too many pairing attempts; wait one minute')
            self.attempts[peer] = (count+1, until)
            digest = self.key(code)
            ident = next((k for k, v in self.codes.items() if v.digest == digest
                          and v.origin == origin and v.active and v.expires > now), None)
            if not ident:
                raise ValueError('配对码无效、未激活、已过期或不属于此访问地址')
            self.sessions = {k:v for k,v in self.sessions.items() if v[0] > now}
            if len(self.sessions) >= 100:
                raise ValueError('Too many browser sessions')
            del self.codes[ident]
            token = secrets.token_urlsafe(48)
            self.sessions[self.key(token)] = (now + 12*3600, origin)
            return token

    def valid(self, token, origin):
        with self.lock:
            expires, issued_for = self.sessions.get(self.key(token), (0, None))
            return issued_for == origin and expires > time.monotonic()

    def revoke(self, token):
        with self.lock:
            self.sessions.pop(self.key(token), None)
