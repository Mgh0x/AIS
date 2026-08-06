# FAZ 013 — Authentication & Session Security (auth)

**Status:** COMPLETE · **Date:** 2026-08-05
**Scope (ROADMAP):** real, production-minded authentication: Argon2id password
hashing, hardened JWT issuance/verification (pinned algorithm + full claims
contract), `POST /v1/auth/login`, real seed credentials, and route-level
authorization primitives.
**Prereqs:** FAZ 012 (tenancy machinery) · **Next:** FAZ 014 (Authorization & RBAC)

---

## 1. Objective

FAZ 005 tracked RISK-016: dev-grade auth (HS256 JWT, placeholder admin hash)
must not reach prod. This phase replaces the placeholder with a defensible
credential + session layer — OWASP 2026 password hashing baseline, a
`TokenService` that never trusts outbound `alg`, and an anti-enumeration login —
while keeping the architecture feature-first (R1) and the async single-session
machinery from FAZ 012.

## 2. Decisions

| ID | Decision | Rationale |
|----|----------|-----------|
| D-013-01 | Passwords stored with **Argon2id** via `Argon2PasswordHasher` (defaults m=65536 KiB, t=3, p=4 — OWASP/PHC 2026 baseline config; verify never raises) | R2026-011: Argon2id is the current #1 memory-hard KDF; defaults chosen are the OWASP baseline for interactive logins; non-raising verify keeps error policy at the caller |
| D-013-02 | `TokenService` issues and verifies JWTs with **pinned HS256** (verify never reads `alg` from the header), `kid` set in the header, strict `iss`/`aud`, and required `sub`/`jti`/`iat`/`nbf`/`exp`; leeway 10 s; TTL from `SC_JWT_TTL_MINUTES` | R2026-011 JWT practice: algorithm pinning kills the classic `alg:none`/RS→HS confusion classes; full claim contracts (incl. `jti`) matter once revocation/session control lands; symmetric HS256 is acceptable single-service and ES256 (with rotation) is the FAZ 020 hardening step |
| D-13-03 | Login is **anti-enumeration**: unknown email and wrong password return byte-identical 401 bodies; inactive account → 403 `ForbiddenError` | Identical-failure prevents account/email oracle via timing or message; 403 for inactive users keeps authn vs authz semantics clean |
| D-13-04 | User/user_role ORM tables live **inside the feature** (`features/auth/infrastructure.py` `UserORM`/`UserRoleORM`), removed from `infrastructure/db/models.py` | Constitution **R1** — `features` may only import `shared/common/features`; the tenants feature set the pattern (`TenantORM`); keeps metadata-on-one-Base intact (FAZ 016) |
| D-13-05 | Shared-kernel error propagation fixed: `ScoutError.__init__` persists a per-raise `detail` override | Discovered during VALIDATE: `ScoutError("msg")` never stored the message (Exception kept it in `.args`, `.detail` stayed the class default) — every `NotFoundError("...")`/401 was returning boilerplate text |
| D-13-06 | No refresh/revocation machinery this phase; TTL is short-leased; status quo for exp-based sessions | Session revocation belongs with user-provisioning + audit (FAZ 014/015); documented as a limitation, not silent |

## 3. Implementation

- **`pyproject.toml`** — `argon2-cffi==25.1.0` via `uv add`.
- **`common/config.py` + `.env.example`** — `jwt_issuer`/`jwt_audience`/`jwt_key_id`
  (defaults `scout-api`/`scout-api`/`scout-1`); R7 auto-checks new keys vs
  `.env.example`.
- **`common/errors.py`** — `UnauthorizedError` (401) + `ForbiddenError` (403);
  `ScoutError.__init__` detail override (D-13-05).
- **`features/auth/`** — `password.py` (`PasswordHasherProtocol`,
  `Argon2PasswordHasher`, `build_argon2_hasher` — OWASP params + PHC string),
  `tokens.py` (`TokenService`, `TokenClaims`; pinned algorithms, `kid`, strict
  claims, 10 s leeway, `ttl_seconds`), `domain.py` (`User`), `ports.py`
  (`UserRepository`), `infrastructure.py` (`UserORM`/`UserRoleORM` +
  `SqlAlchemyUserRepository`), `application.py` (`AuthService.authenticate` →
  `AuthenticatedSession`).
- **`api/`** — `schemas.py` (`LoginRequest` with email constraint harness,
  `LoginResponse`, `LoginUserResponse`); `auth.py` router (`POST /auth/login`);
  `main.py` (router at `api_prefix`, generic `ScoutError` handler →
  `{"code","detail"}`); `deps.py` (`authorize_token` now calls
  `TokenService.verify`; `CurrentUser` gains `jti`; new `require_role(role)`
  factory → 403).
- **`infrastructure/db/seed.py`** — real Argon2id hash of the dev-only password
  (placeholder string removed); explicit `flush()` per dependency group so the
  seed also works against a live PostgreSQL (see VALIDATE issue 1).
- Networking/wiring unchanged (async only, ADR-012). No ADR was needed: no
  decision below alters existing ADRs.

## 4. Validation

- Gates: ruff clean, mypy clean (**43 files**), **101 tests passed** (98 unit +
  3 integration against live `scout_test` PostgreSQL), constitution
  `0 fail(s), 0 warn(s)`.
- New tests: `test_auth_password.py` (5 — incl. an assertion pinning the OWASP
  params in the PHC string `"m=65536,t=3,p=4"`), `test_auth_tokens.py` (10 —
  roundtrip/expiry/tamper/wrong-iss/wrong-aud/`alg:none`/missing-claim/`kid`
  header/ttl), `test_auth_application.py` (6 — success, wrong password, unknown
  email-same-error, inactive→403, session roundtrip), `test_auth_repository.py`
  (1 integration — user+roles roundtrip over real PG).
- **Live E2E (scout_test)**: seeded real Argon2 user via `seed.main()`; then
  TestClient: `POST /v1/auth/login` — wrong password 401 & unknown email 401
  with **identical** `{"code":"unauthorized","detail":"Incorrect email or
  password."}`; correct creds → 200 `{access_token, expires_in, token_type,
  user{email, roles, display_name, active}}`; verified token parses through
  `authorize_token` → `CurrentUser(subject, roles=['admin'], jti)`. Public
  `/health/live` remains open.
- **Seed fix proof**: the repeated FK-ordering patch made `seed.main()` the
  first-ever successful full seed against a live DB (dev `scout` had 0 tables).

### Issues found during VALIDATE
1. **SQLAlchemy flush ordering (root cause found twice)**: when rows are added
   as independent pending objects with plain FK columns and **no
   `relationship()` edge**, the unit of work does not topologically order the
   INSERTs by FK; the observed emission order was table-name order
   (`user_roles` *before* `users`, `clubs` *before* `competitions`), producing
   `IntegrityError: FK ... not present`. This is why neither the repository
   test multi-row insert nor `seed.main()` ever worked against real PG. Fix:
   explicit `await session.flush()` after each parent group (seed + test).
   Worth an ADR/joint note for FAZ 016 migrate/seeding work.
2. `pyjwt.types.Options` is a `TypedDict` (`require: list[str]`) — a plain
   `dict` failed mypy arg-type; casted + `_REQUIRED_CLAIMS` is a tuple.
3. Fixed-`now` (2026-08-05 12:00) test fixture instantly produced expired
   tokens whenever the wall clock passed 13:00 — switched to `now =
   datetime.now(UTC).replace(microsecond=0)` so issuance/expiry assertions hold
   at any run time.
4. `ScoutError("msg")` was losing the message (D-13-05) — found by the
   wrong-password 401 returning a generic detail; fixed and covered.
5. `jwt.decode` without an explicit `audience` raises `InvalidAudienceError`
   for claims carrying `aud` — the badge test of the expiration test needed
   `audience=` passed explicitly.

## 5. Self-Review Findings

| ID | Finding | Disposition |
|----|---------|-------------|
| SR-13-01 | HS256 remains symmetric (shared-secret) — secret rotation requires downtime-avoiding dual-signing | Accepted: single-service HS256 is sound (R2026-011); ES256/PEM + dual `kid` rotation is the tracked FAZ 020 path of RISK-016 |
| SR-13-02 | Route-level RBAC gates exist (`require_role`); the decision-domain repositories still have no service-layer authorization | Correct per roadmap (FAZ 014 is Authorization & RBAC); threat-model row for RBAC-bypass stays `[existing/planned]` |
| SR-13-03 | Dev-only seed password hash is still a single deterministic password | Documented, hashed (no plaintext), and clearly dev-only; real provisioning is ops (FAZ 037/097) |
| SR-13-04 | No user-provisioning/change-password endpoints yet — login has one user | Intentional (FAZ 014 scope); `AuthService` ports make it additive |
| SR-13-05 | Rate limiter uses `request.client.host`; behind a proxy this is unreliable without `X-Forwarded-For` | In-memory and dev-grade by design; the distributed Redis limiter (FAZ 020) must solve identity keys |
| SR-13-06 | `TokenService` key config duplicates `JWT_SECRET` retrieval between service and deps (`get_settings`) | Trivial DRY debt; acceptable — service is settings-driven, deps keep FastAPI dependency idiom |

## 6. Risk Impact

- **RISK-016 mitigated (FAZ 013 half)**: placeholder admin hash replaced with
  Argon2id; `TokenService` removes the JWT-confusion class entirely. Remaining:
  curve (ES512) + rotation automation + distributed limiter — FAZ 020.
- Threat model rows updated to `[existing]`: JWT forgery/replay (pinned HS256 +
  `kid` + claims), admin default creds → hashed. RBAC row partial.
- `SECURITY.md` bumped to v0.3. No new risks introduced.

## 7. Artifacts

- Research **R2026-011** (logged before implementation; OWASP password storage +
  PyJWT best practices).
- Code: `scout/common/errors.py`, `features/auth/{password,tokens,domain,
  ports,infrastructure,application}.py`, `api/{auth,deps,schemas,main}.py`,
  `common/config.py`, `infrastructure/db/seed.py`, `.env.example`.
- Tests: `test_auth_password.py`, `test_auth_tokens.py`,
  `test_auth_application.py`, `test_auth_repository.py`.
- Docs: `SECURITY.md` v0.3, `docs/THREAT_MODEL.md`, `RISK_REGISTER.md`,
  `CONFIGURATION.md` (JWT rows, R7-driven).