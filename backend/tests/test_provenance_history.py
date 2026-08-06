"""Provenance governance history — pre-change snapshots (FAZ 020, H-007).

`verify_dataset`/`verify_provider` and the license/dataset save paths update
`licenses`/`providers`/`datasets` rows in place. Migration 0013 adds a
BEFORE UPDATE trigger on each that captures the pre-change row into an
append-only `provenance_history` table, so terms that applied to earlier
ingestion are never lost even after a later re-verification changes them.
This proves the mechanism end to end against real PostgreSQL, and that the
history table itself is WORM (matching audit_events/raw_manifests).
"""

from __future__ import annotations

import json
import os
import uuid

import asyncpg
import pytest

pytestmark = pytest.mark.integration

_TEST_DB_URL = os.environ.get("SC_TEST_DATABASE_URL")
_OWNER_DB_URL = os.environ.get("SC_MIGRATION_DATABASE_URL") or _TEST_DB_URL
_APP_DB_URL = os.environ.get(
    "SC_APP_ROLE_TEST_URL",
    "postgresql://scout_app:scout-app-dev-only@localhost:5432/scout_test",
)

if not _TEST_DB_URL:
    pytestmark = [
        pytest.mark.integration,
        pytest.mark.skip(reason="SC_TEST_DATABASE_URL not set"),
    ]


def _dsn(url: str) -> str:
    return url.replace("postgresql+asyncpg://", "postgresql://")


@pytest.fixture
async def seeded_license() -> str:
    license_id = str(uuid.uuid4())
    owner_conn = await asyncpg.connect(_dsn(_OWNER_DB_URL or ""))
    try:
        await owner_conn.execute(
            "INSERT INTO licenses (id, code, name, family, url, source, version) "
            "VALUES ($1, $2, 'Original Name', 'custom', 'https://example.test', 'test', '1')",
            license_id,
            f"history-test-{license_id[:8]}",
        )
        yield license_id
    finally:
        await owner_conn.execute("ALTER TABLE provenance_history DISABLE TRIGGER USER")
        await owner_conn.execute(
            "DELETE FROM provenance_history WHERE entity_id = $1", license_id
        )
        await owner_conn.execute("ALTER TABLE provenance_history ENABLE TRIGGER USER")
        await owner_conn.execute("DELETE FROM licenses WHERE id = $1", license_id)
        await owner_conn.close()


async def test_update_captures_pre_change_snapshot(seeded_license: str) -> None:
    conn = await asyncpg.connect(_dsn(_OWNER_DB_URL or ""))
    try:
        await conn.execute(
            "UPDATE licenses SET name = 'Renamed', commercial_allowed = true WHERE id = $1",
            seeded_license,
        )
        row = await conn.fetchrow(
            "SELECT entity_type, snapshot FROM provenance_history WHERE entity_id = $1",
            seeded_license,
        )
        assert row is not None
        assert row["entity_type"] == "license"
        snapshot = json.loads(row["snapshot"])
        assert snapshot["name"] == "Original Name"
        assert snapshot["commercial_allowed"] is None

        current = await conn.fetchrow(
            "SELECT name, commercial_allowed FROM licenses WHERE id = $1", seeded_license
        )
        assert current["name"] == "Renamed"
        assert current["commercial_allowed"] is True
    finally:
        await conn.close()


async def test_multiple_updates_preserve_every_prior_version(seeded_license: str) -> None:
    conn = await asyncpg.connect(_dsn(_OWNER_DB_URL or ""))
    try:
        await conn.execute("UPDATE licenses SET name = 'Second' WHERE id = $1", seeded_license)
        await conn.execute("UPDATE licenses SET name = 'Third' WHERE id = $1", seeded_license)
        names = [
            json.loads(r["snapshot"])["name"]
            for r in await conn.fetch(
                "SELECT snapshot FROM provenance_history "
                "WHERE entity_id = $1 ORDER BY created_at",
                seeded_license,
            )
        ]
        assert names == ["Original Name", "Second"]
    finally:
        await conn.close()


async def test_app_role_cannot_tamper_with_history(seeded_license: str) -> None:
    owner_conn = await asyncpg.connect(_dsn(_OWNER_DB_URL or ""))
    try:
        await owner_conn.execute(
            "UPDATE licenses SET name = 'Changed' WHERE id = $1", seeded_license
        )
    finally:
        await owner_conn.close()

    app_conn = await asyncpg.connect(_dsn(_APP_DB_URL))
    try:
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await app_conn.execute(
                "UPDATE provenance_history SET snapshot = '{}'::jsonb WHERE entity_id = $1",
                seeded_license,
            )
    finally:
        await app_conn.close()
