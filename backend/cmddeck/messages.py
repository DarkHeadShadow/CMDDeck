"""Kétnyelvű (HU/EN) felhasználói üzenetek a backendben (M5).

A magyar szöveg marad az elsődleges (CLI, naplók, régi kliensek a ``detail`` mezőt
olvassák); az angol párja külön mezőben megy a felületnek, amely a nyelvváltó szerint
választ. Így egyetlen hibaüzenet sem marad fordítatlan az angol felületen.
"""

from __future__ import annotations


class BilingualError(ValueError):
    """Hiba magyar és angol üzenettel. ``str(error)`` a magyar szöveg."""

    def __init__(self, hu: str, en: str = "") -> None:
        super().__init__(hu)
        self.hu = hu
        self.en = en or hu


class ApiError(Exception):
    """HTTP-hiba kétnyelvű üzenettel; az API kezelője ``{detail, detail_en}`` választ ad."""

    def __init__(self, status: int, hu: str, en: str) -> None:
        super().__init__(hu)
        self.status, self.hu, self.en = status, hu, en

    @classmethod
    def from_error(cls, status: int, error: BilingualError) -> "ApiError":
        return cls(status, error.hu, error.en)
