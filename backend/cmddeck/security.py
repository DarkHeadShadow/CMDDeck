"""Helyi munkamenet és kérésvédelem (terv 9. fejezet).

Fenyegetés: a böngészőben megnyitott bármely idegen weboldal küldhet kérést a
127.0.0.1-en futó szerverre. Védekezés rétegei:

1. Host-ellenőrzés – DNS-rebinding ellen: az idegen domain a 127.0.0.1-re
   irányíthat, de a böngésző ilyenkor is az idegen Host fejlécet küldi.
2. Egyszer használatos indító azonosító – csak az indító (vagy a második példány
   az instance-titokkal) kaphat munkamenetet; a /launch URL egyszer érvényes.
3. Munkamenet-süti – HttpOnly, SameSite=Strict: idegen oldalról indított kérés
   nem viszi magával, és szkript sem olvashatja.
4. CSRF-token + Origin-ellenőrzés minden módosító (nem GET) kérésnél.

Szerver módban (közös katalógus) az indító azonosító helyett jelszavas belépés ad
munkamenetet; a munkamenethez felhasználónév tartozik, és tétlenség után lejár.
"""

from __future__ import annotations

import hmac
import secrets
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

SESSION_COOKIE = "cmddeck_session"
CSRF_HEADER = "x-cmddeck-csrf"
INSTANCE_HEADER = "x-cmddeck-instance"


@dataclass
class SessionManager:
    allowed_hosts: set[str]
    allowed_origins: set[str]
    instance_secret: str = field(default_factory=lambda: secrets.token_urlsafe(32))
    _launch_tokens: set[str] = field(default_factory=set)
    _sessions: dict[str, str] = field(default_factory=dict)  # session-azonosító → CSRF-token
    _lock: threading.Lock = field(default_factory=threading.Lock)
    # Szerver mód: munkamenet → (felhasználónév, utolsó használat); tétlenségi lejárat.
    idle_timeout_s: float = 12 * 3600
    clock: Callable[[], float] = time.monotonic
    _users: dict[str, list] = field(default_factory=dict)

    def new_user_session(self, username: str) -> str:
        """Belépés után: új munkamenet a felhasználóhoz (a korábbi azonosító nem lesz újra érvényes)."""
        session_id = secrets.token_urlsafe(32)
        with self._lock:
            self._sessions[session_id] = secrets.token_urlsafe(32)
            self._users[session_id] = [username, self.clock()]
        return session_id

    def user_of(self, session_id: str | None) -> str | None:
        """A munkamenet felhasználója; lejárt munkamenetet töröl. Használat frissíti az időt."""
        if not session_id:
            return None
        with self._lock:
            entry = self._users.get(session_id)
            if entry is None:
                return None
            now = self.clock()
            if now - entry[1] > self.idle_timeout_s:
                self._users.pop(session_id, None)
                self._sessions.pop(session_id, None)
                return None
            entry[1] = now
            return entry[0]

    def end_session(self, session_id: str | None) -> None:
        with self._lock:
            self._sessions.pop(session_id or "", None)
            self._users.pop(session_id or "", None)

    def new_launch_token(self) -> str:
        token = secrets.token_urlsafe(24)
        with self._lock:
            self._launch_tokens.add(token)
        return token

    def redeem_launch_token(self, token: str) -> str | None:
        """Beváltja az indító azonosítót. Egyszer használatos: beváltás után törlődik,
        így a böngészőelőzményből vagy naplóból kiolvasott URL már nem ér semmit."""
        with self._lock:
            if token not in self._launch_tokens:
                return None
            self._launch_tokens.discard(token)
            session_id = secrets.token_urlsafe(32)
            self._sessions[session_id] = secrets.token_urlsafe(32)
            return session_id

    def csrf_for(self, session_id: str | None) -> str | None:
        if not session_id:
            return None
        with self._lock:
            return self._sessions.get(session_id)

    def host_ok(self, host: str | None) -> bool:
        return host in self.allowed_hosts

    def origin_ok(self, origin: str | None) -> bool:
        # Hiányzó Origin: nem böngészőből jövő kérés (pl. curl). Azt a CSRF-token
        # úgyis megállítja, ha nincs munkamenete; ezért itt nem tiltjuk.
        return origin is None or origin in self.allowed_origins

    def csrf_ok(self, session_id: str | None, token: str | None) -> bool:
        expected = self.csrf_for(session_id)
        # Állandó idejű összehasonlítás, hogy időzítésből ne lehessen tokent találgatni.
        return bool(expected and token and hmac.compare_digest(expected, token))

    def instance_ok(self, secret: str | None) -> bool:
        return bool(secret) and hmac.compare_digest(secret, self.instance_secret)
