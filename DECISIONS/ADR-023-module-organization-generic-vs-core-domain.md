# ADR-023: Module organization — vertical slices for generic subdomains, layers for the core domain

- **Status**: accepted · **Date**: 2026-08-07 · **Decision makers**: product owner (user), engineering
- **Relates**: FAZ 020.1, ADR-005 (canonical monorepo root), ADR-012 (single async stack), ENGINEERING_CONSTITUTION R1 · **Supersedes**: —

## Context

The codebase carries two different module-organization styles at once, and
until this ADR neither was written down anywhere:

- `features/auth/`, `features/audit/`, `features/tenants/` are **vertical
  slices** — each owns its own `domain.py`, `application.py`,
  `infrastructure.py` and `ports.py`, and is self-contained.
- `players`, `clubs`, `competitions`, `metrics`, `decisions`, `roles`,
  `provenance` and `reference` are organized as **horizontal layers**, split
  across the top-level `domain/`, `application/` and `infrastructure/`
  packages.

`README.md` listed "feature-first" as a project principle, which described
only 3 of 11 contexts and so read as an unkept promise; a reviewer would
reasonably conclude the codebase was drifting. `ENGINEERING_CONSTITUTION.md`
carried the same unqualified phrase.

Reviewing the actual contexts, the split is not arbitrary. The three
`features/` modules are **generic subdomains** in the DDD sense: they solve
problems (authentication, audit logging, tenancy) that are not the football
recruitment domain, have few dependencies on it, and could in principle be
replaced by third-party components without touching the core. The other
eight are the **core domain**, and they are densely interconnected by nature
— a metric references a player and a competition, a decision references a
player, a club, a role, a metric bundle and a model registry record. Forcing
those into isolated vertical slices would either produce circular imports or
push most of the interesting types into a shared module anyway, recreating
the layers under a different name.

The genuine cost of the undocumented split was not the split itself but its
consequence: `infrastructure/db/repositories.py` had grown to 1455 lines
holding 11 repository classes that imported from 8 different domain
contexts, plus 20 module-level row→domain mapping functions. Every new
context added to it. FAZ 021 (ingestion) introduces match/event/appearance
repositories, which would have pushed it past 2000 lines.

## Decision

**Generic subdomains live in `features/<name>/` as vertical slices. The
football core domain stays in the `domain/` + `application/` +
`infrastructure/` layers.**

Binding rules:

1. A new module belongs in `features/` only if it is a generic subdomain —
   it does not encode football recruitment knowledge, and removing the
   football domain entirely would leave it still coherent. Auth, audit and
   tenancy qualify. Anything reasoning about players, matches, metrics,
   roles or transfers does not.
2. Core-domain code stays layered, and the layer rules from the constitution
   continue to apply unchanged: `domain/` performs zero I/O, `application/`
   depends on ports rather than concrete adapters, `infrastructure/`
   implements those ports.
3. **Within `infrastructure/db/repositories/`, one module per bounded
   context.** A repository module owns its own row→domain mapping functions
   and its own enum-lookup constants. Adding a context means adding a
   module and re-exporting it from `__init__.py` — never growing an existing
   module to cover a second context.
4. `scout.infrastructure.db.repositories` remains the public import path.
   Callers import names from the package, not from its submodules, so the
   internal layout can change again without touching call sites.

## Consequences

- `repositories.py` (1455 lines) became the `repositories/` package: `clubs`,
  `competitions`, `decisions`, `identity`, `metrics`, `players`,
  `provenance`, `reference`, `registry`, `roles`. Largest module is now 360
  lines. Behavior is unchanged — 264/264 tests pass identically, and all four
  existing import sites were untouched because `__init__.py` re-exports every
  public name.
- Three dead module-level constants surfaced during the split and were
  removed: `_RESOLUTION_DECISIONS`, `_ENTITY_TYPES`, `_PROVIDER_NAMES`. They
  had no readers; `ruff`'s unused-import rules do not catch unused
  module-level assignments, which is why they had survived every prior gate.
- FAZ 021 adds its repositories as new modules rather than growing a shared
  one, so the ingestion work does not re-create the god file.
- `README.md` and `ENGINEERING_CONSTITUTION.md` no longer claim unqualified
  "feature-first"; both now state the rule as decided here.
- This ADR does not require migrating existing code in either direction. The
  current placement of every module is already conformant.

## Alternatives rejected

- **Migrate everything to `features/`** (full vertical slicing). Rejected:
  the core domain's mutual dependencies (`metrics → players + competitions`,
  `decisions → nearly everything`) make genuinely independent slices
  impossible without a shared kernel that would hold most of the domain,
  so the result would be layers wearing vertical-slice directory names. It
  is also a large, high-risk move across a codebase that had just passed its
  Phase 20 gate, and it would not have fixed the actual pain — the god
  repository file — any better than the split above.
- **Migrate everything to layers** (dissolve `features/`). Rejected: it
  would move auth, audit and tenancy into the same shared `infrastructure/db`
  surface, making the god-file problem strictly worse, and it would discard
  a genuine and useful boundary around three subsystems that are correctly
  isolated today.
- **Leave both styles undocumented and only split the repository file.**
  Rejected: the split itself requires a rule to split along, and without a
  written rule the next context added would re-open the question. The
  constitution's R6 gate exists precisely so architectural rules are
  discoverable rather than folklore.
