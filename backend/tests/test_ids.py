"""Typed ID helpers."""

from __future__ import annotations

from scout.common.ids import new_id


def test_new_id_returns_valid_uuid() -> None:
    import uuid

    result = new_id()
    uuid.UUID(result)


def test_new_id_returns_unique_values() -> None:
    results = {new_id() for _ in range(10)}
    assert len(results) == 10
