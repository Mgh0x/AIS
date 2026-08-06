"""User identity for authentication (BC-1)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class User:
    id: str
    email: str
    display_name: str
    active: bool
    password_hash: str
