# FAZ 009 — Configuration Management

**Status:** COMPLETE · **Date:** 2026-08-05
**Scope (ROADMAP):** hardened, documented, machine-checked runtime configuration.
**Prereqs:** FAZ 008 (local infra up) · **Next:** FAZ 010 (Observability Foundation)

---

## 1. Objective

Make configuration a typed, validated, fail-fast contract instead of scattered
env reads: one Settings class, one env prefix, documented variables, secrets
protected and placeholder-guarded, `.env` loading independent of the process
CWD, and drift between `.env.example` and the schema machine-checked on every
gate run.

## 2. Decisions

| ID | Decision | Rationale |
|----|----------|-----------|
| D-009-01 | Dotenv path anchored to repo root (`_ENV_FILE = Path(__file__).parents[4] / ".env"`) | Relative paths silently resolve against CWD (research R2026-006); backend runs from `backend/` in Makefile/CI |
| D-009-02 | `SC_JWT_SECRET` + `SC_OBJECT_STORE_SECRET_KEY` typed `SecretStr` | `model_dump()`/logs mask them; usage sites call `.get_secret_value()` (deps.py:105) |
| D-009-03 | Production placeholder guard (`model_validator`) | Fail fast: `SC_ENVIRONMENT=production` + placeholder secret ⇒ startup error, not first-request surprise |
| D-009-04 | `SC_JWT_SECRET` min 32 bytes in every environment | PyJWT `InsecureKeyLengthWarning` (RFC 7518 §3.2); dev placeholder lengthened accordingly |
| D-009-05 | Complex env values (lists) JSON-only; CSV fallback validator removed | pydantic-settings env source JSON-decodes complex fields itself and raises `SettingsError` before any `mode="before"` validator — CSV was dead code |
| D-009-06 | New constitution rule **R7**: every `SC_*` key in `.env.example` maps to a Settings field (FAIL), every field documented in `.env.example` (WARN) | Machine-checked sync; caught a real drift in INSPECT |
| D-009-07 | `SC_ENV` retired; canonical key `SC_ENVIRONMENT` | `.env.example` had `SC_ENV` which never bound to any field (`environment` ⇒ `SC_ENVIRONMENT`) |
| D-009-08 | `docs/CONFIGURATION.md` = single documentation home (31 vars) | One place to see required/secret/default for every var |

## 3. Implementation

- `backend/src/scout/common/config.py`
  - `_ENV_FILE` anchored to repo root (parents[4] — verified by test).
  - `jwt_secret`/`object_store_secret_key` → `SecretStr`; `deps.py` JWT decode
    switched to `.get_secret_value()`.
  - `model_validator` production guard against `_PLACEHOLDER_SECRETS`
    (`change-me-in-production…`, `scout-secret`, `secret`, `changeme`).
  - `jwt_secret` min-length validator (≥32 bytes); dev default lengthened to
    42 chars (PyJWT warning eliminated — verified).
  - Positive-int validators for `minimum_games_underpinning`,
    `rate_limit_per_minute`; CORS CSV-branch validator removed (D-009-05).
- `.env.example` — `SC_ENV`→`SC_ENVIRONMENT`; added `SC_RAW_STORE_PATH` and
  `SC_TENANT_HEADER`; production/byte-length warnings in comments.
- `backend/scripts/constitution_check.py` — **R7** (AST-based; no runtime import,
  pre-commit-safe under bare python): unbound `.env.example` keys FAIL,
  undocumented fields WARN.
- `docs/CONFIGURATION.md` — rules, full variable table (type/default/secret),
  per-environment matrix.
- `backend/tests/test_config.py` — 16 tests (see §4).

## 4. Validation

- Gates: ruff clean, mypy clean (32 modules), **45 tests passed** (29 prior + 16 new).
- `constitution_check.py` → `0 fail(s), 0 warn(s)`; negative probe with a bogus
  `SC_BOGUS_KEY` correctly FAILs R7, removed afterwards.
- Test coverage highlights: env precedence over defaults; JSON CORS parsing;
  invalid environment/threshold/zero-rate-limit rejected; production rejects
  placeholder JWT and object-store keys; production accepts real secrets;
  short JWT secret rejected with "32 bytes" message; `model_dump(mode="json")`
  masks secrets (`**********`); `sync_database_url()` derivation; tmp dotenv
  file loading; `_ENV_FILE` equals `<repo>/.env`; `.env.example`↔Settings sync
  both directions; `get_settings()` cache + `reload_settings()`.
- Smoke: `get_settings()` + token signing runs without PyJWT warnings.

### Issues found during VALIDATE
1. `_ENV_FILE` used `parents[3]` (resolved to `backend/`) — corrected to `parents[4]`.
2. CSV CORS env values crash before field validation (pydantic-settings JSON
   decode) — CSV branch removed, JSON-only documented (D-009-05).
3. R7 regex missed the multiline flag — only the first line matched
   ("no SC_ keys found"); fixed with `re.MULTILINE`.
4. PyJWT `InsecureKeyLengthWarning` on dev placeholder — min-length validator
   + lengthened default (D-009-04).
5. `model_dump()` default mode returns raw `SecretStr` (not masked) —
   serialization masking verified via `model_dump(mode="json")`.

## 5. Self-Review Findings

| ID | Finding | Disposition |
|----|---------|-------------|
| SR-009-01 | `extra="ignore"` still on Settings — unknown `SC_*` vars pass silently | Deliberate: infra vars (e.g. `AWS_*` in containers) must not crash; R7 keeps `.env.example` honest |
| SR-009-02 | `raw_store_path` default remains CWD-relative | Consumption (DuckDB) lands FAZ 023; revisit with data dir policy then |
| SR-009-03 | Secret rotation/manager integration (Vault/cloud) deferred | Documented in CONFIGURATION.md; local dev has no managed store — revisit at security hardening (FAZ 97) |
| SR-009-04 | `debug` flag not cross-checked against production | Guard added later if needed; current API has no debug-only behavior |
| SR-009-05 | Config tests rely on `monkeypatch.delenv` isolation | Deterministic per run; CI runs them fresh |
| SR-009-06 | JWT dev default is a knowable value even though ≥32 bytes | Fine for local dev; production guard + real secret rotation remain the boundary |

## 6. Risk Impact

- No new risks. Directly reduces the "placeholder secret" class (RISK-016/017
  adjacent, auth maturity untouched — FAZ 013).
- Retired one latent misconfiguration (`SC_ENV` dead key) and one crash path
  (CSV CORS values).

## 7. Artifacts

- `docs/CONFIGURATION.md`, R7 in `constitution_check.py`, `tests/test_config.py`
  (16), research R2026-006.
