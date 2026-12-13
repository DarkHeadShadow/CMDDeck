"""Felhasználói fiókok a szerver módhoz (közös katalógus, Proxmox LXC).

* Két szerep: ``reader`` (csak olvas) és ``editor`` (módosíthat is).
* Jelszó: scrypt (n=2^15, r=8, p=1, 16 bájtos só), csak a hash tárolódik.
  Ellenőrzéskor állandó idejű összehasonlítás; ismeretlen névnél is lefut egy
  hash-számítás, hogy a válaszidőből ne derüljön ki, létezik-e a fiók.
* Fiókot csak a szerveren, parancssorból lehet kezelni (``cmddeck user …``); a
  webes felületen nincs regisztráció és fiókkezelés.
* Hibás próbálkozásoknál (név + cím szerint) növekvő zárolás: LoginThrottle.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import sqlite3
import threading
import time
from dataclasses import dataclass, field

from .db import transaction, utc_now
from .messages import BilingualError

ROLES = ("reader", "editor")
USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{2,31}$")
PASSWORD_MIN = 10
PASSWORD_MAX = 256
_N, _R, _P, _DKLEN = 2**15, 8, 1, 32
_MAXMEM = 64 * 1024 * 1024


class AccountError(BilingualError):
    """Kétnyelvű fiókhiba."""


@dataclass(frozen=True)
class User:
    id: int
    username: str
    role: str
    disabled: bool

    @property
    def can_edit(self) -> bool:
        return self.role == "editor" and not self.disabled


# ------------------------------------------------------------------ jelszó


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, maxmem=_MAXMEM, dklen=_DKLEN)
    return "scrypt${}${}${}${}${}".format(_N, _R, _P, base64.b64encode(salt).decode(), base64.b64encode(digest).decode())


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt_b64, digest_b64 = stored.split("$")
        if scheme != "scrypt":
            return False
        expected = base64.b64decode(digest_b64)
        actual = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt_b64), n=int(n), r=int(r), p=int(p),
                                maxmem=_MAXMEM, dklen=len(expected))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


# Ismeretlen felhasználónál ezzel számolunk, hogy a válaszidő ugyanannyi legyen.
_DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


def check_username(username: str) -> str:
    name = username.strip().lower()
    if not USERNAME_RE.match(name):
        raise AccountError("A felhasználónév 3–32 karakter: kisbetű, szám, pont, kötőjel, aláhúzás (betűvel vagy számmal kezdődik)",
                           "The username is 3–32 characters: lowercase letters, digits, dot, hyphen, underscore (starting with a letter or digit)")
    return name


def check_password(password: str) -> str:
    if not PASSWORD_MIN <= len(password) <= PASSWORD_MAX:
        raise AccountError(f"A jelszó legalább {PASSWORD_MIN} karakter legyen",
                           f"The password must be at least {PASSWORD_MIN} characters")
    return password


def check_role(role: str) -> str:
    if role not in ROLES:
        raise AccountError("A szerep: reader (olvasó) vagy editor (szerkesztő)", "The role is reader or editor")
    return role


# ------------------------------------------------------------------ fiókok


def _row_user(row: sqlite3.Row) -> User:
    return User(id=row["id"], username=row["username"], role=row["role"], disabled=bool(row["disabled"]))


def get_user(conn: sqlite3.Connection, username: str) -> User | None:
    row = conn.execute("SELECT * FROM users WHERE username = ?", (username.strip().lower(),)).fetchone()
    return _row_user(row) if row else None


def list_users(conn: sqlite3.Connection) -> list[User]:
    return [_row_user(r) for r in conn.execute("SELECT * FROM users ORDER BY username")]


def add_user(conn: sqlite3.Connection, username: str, password: str, role: str) -> User:
    name, role = check_username(username), check_role(role)
    check_password(password)
    if get_user(conn, name):
        raise AccountError(f"Már van ilyen felhasználó: {name}", f"User already exists: {name}")
    now = utc_now()
    with transaction(conn):
        conn.execute("INSERT INTO users (username, password_hash, role, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                     (name, hash_password(password), role, now, now))
    return get_user(conn, name)  # type: ignore[return-value]


def _update(conn: sqlite3.Connection, username: str, column: str, value: object) -> User:
    user = get_user(conn, username)
    if not user:
        raise AccountError(f"Nincs ilyen felhasználó: {username}", f"No such user: {username}")
    with transaction(conn):
        conn.execute(f"UPDATE users SET {column} = ?, updated_at = ? WHERE id = ?", (value, utc_now(), user.id))
    return get_user(conn, username)  # type: ignore[return-value]


def set_password(conn: sqlite3.Connection, username: str, password: str) -> User:
    return _update(conn, username, "password_hash", hash_password(check_password(password)))


def set_role(conn: sqlite3.Connection, username: str, role: str) -> User:
    return _update(conn, username, "role", check_role(role))


def set_disabled(conn: sqlite3.Connection, username: str, disabled: bool) -> User:
    return _update(conn, username, "disabled", int(disabled))


def delete_user(conn: sqlite3.Connection, username: str) -> None:
    user = get_user(conn, username)
    if not user:
        raise AccountError(f"Nincs ilyen felhasználó: {username}", f"No such user: {username}")
    with transaction(conn):
        conn.execute("DELETE FROM users WHERE id = ?", (user.id,))


def authenticate(conn: sqlite3.Connection, username: str, password: str) -> User | None:
    """Sikeres belépésnél a felhasználó, egyébként None (az okot nem áruljuk el)."""
    row = conn.execute("SELECT * FROM users WHERE username = ?", (username.strip().lower(),)).fetchone()
    if row is None:
        verify_password(password, _DUMMY_HASH)
        return None
    if not verify_password(password[:PASSWORD_MAX], row["password_hash"]) or row["disabled"]:
        return None
    return _row_user(row)


# ------------------------------------------------------------------ zárolás


@dataclass
class LoginThrottle:
    """Hibás belépések után növekvő várakozás (név + kliens címe szerint).

    ``free_attempts`` hiba után 2, 4, 8 … másodperc, legfeljebb ``max_delay``; sikeres
    belépés törli. Memóriában van: újraindítás után nulláról indul (ez elfogadható,
    mert a scrypt-hash miatt a találgatás amúgy is lassú)."""

    free_attempts: int = 5
    max_delay: float = 300.0
    clock: callable = time.monotonic  # type: ignore[valid-type]
    _state: dict[str, tuple[int, float]] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def _key(self, username: str, client: str) -> str:
        return f"{username.strip().lower()}|{client}"

    def retry_after(self, username: str, client: str) -> float:
        with self._lock:
            failures, until = self._state.get(self._key(username, client), (0, 0.0))
        return max(0.0, until - self.clock())

    def failed(self, username: str, client: str) -> None:
        key = self._key(username, client)
        with self._lock:
            failures = self._state.get(key, (0, 0.0))[0] + 1
            delay = 0.0 if failures < self.free_attempts else min(self.max_delay, 2.0 ** (failures - self.free_attempts + 1))
            self._state[key] = (failures, self.clock() + delay)

    def succeeded(self, username: str, client: str) -> None:
        with self._lock:
            self._state.pop(self._key(username, client), None)
