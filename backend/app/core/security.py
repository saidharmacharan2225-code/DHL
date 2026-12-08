"""Password hashing, JWT handling and a small login rate limiter."""

import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt

from app.core.config import get_settings

ALGORITHM = "HS256"
ROLES = ("admin", "controller", "analyst")


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(user_id: int, role: str) -> tuple[str, int]:
    settings = get_settings()
    expires_in = settings.jwt_expire_minutes * 60
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=expires_in)).timestamp()),
        "jti": secrets.token_hex(8),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=ALGORITHM), expires_in


def decode_access_token(token: str) -> dict:
    return jwt.decode(token, get_settings().jwt_secret, algorithms=[ALGORITHM])


class RateLimiter:
    """Sliding-window limiter kept in memory. Fine for a single instance."""

    def __init__(self, max_hits: int, window_seconds: float):
        self.max_hits = max_hits
        self.window = window_seconds
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > self.window:
                q.popleft()
            if len(q) >= self.max_hits:
                return False
            q.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


login_limiter = RateLimiter(max_hits=8, window_seconds=60)


class StreamTickets:
    """One-time, short-lived tickets so EventSource never carries the JWT in the URL.

    A ticket is a signed token of its own (purpose "stream", 60 second expiry), so any
    instance can check it. Used ticket ids are remembered until they expire.
    """

    def __init__(self, ttl_seconds: int = 60):
        self.ttl = ttl_seconds
        self._used: dict[str, float] = {}
        self._lock = threading.Lock()

    def issue(self, user_id: int) -> str:
        now = datetime.now(UTC)
        payload = {"sub": str(user_id), "purpose": "stream", "jti": secrets.token_hex(12),
                   "exp": int((now + timedelta(seconds=self.ttl)).timestamp())}
        return jwt.encode(payload, get_settings().jwt_secret, algorithm=ALGORITHM)

    def redeem(self, ticket: str) -> int | None:
        try:
            payload = jwt.decode(ticket, get_settings().jwt_secret, algorithms=[ALGORITHM])
        except jwt.PyJWTError:
            return None
        if payload.get("purpose") != "stream":
            return None
        now = time.time()
        with self._lock:
            self._used = {k: v for k, v in self._used.items() if v > now}
            if payload["jti"] in self._used:
                return None
            self._used[payload["jti"]] = float(payload["exp"])
        return int(payload["sub"])


stream_tickets = StreamTickets()
