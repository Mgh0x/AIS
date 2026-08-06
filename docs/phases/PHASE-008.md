# FAZ 008 — Local Infrastructure

**Status:** COMPLETE · **Date:** 2026-08-05
**Scope (ROADMAP):** PG, Redis, object storage, MLflow, observability — local dev stack.
**Prereqs:** FAZ 007 (CI green) · **Next:** FAZ 009

---

## 1. Objective

One-command local stack for every external dependency the product needs:
relational DB (PG), cache/queue (Redis), S3-compatible object storage (MinIO),
model tracking/registry (MLflow), and observability plumbing
(OTel collector, Prometheus, Grafana). Backend config and `.env.example`
extended so FAZ 009+ features can consume them without another infra phase.

## 2. Decisions

| ID | Decision | Rationale |
|----|----------|-----------|
| D-008-01 | `docker compose up -d --wait` = full stack; PG+Redis only for `--profile core` runs | One command for dev; resource-light for everyday work |
| D-008-02 | Image tags pinned & manifest-verified (R2026-005) | Reproducible local + prod-consistent versions |
| D-008-03 | MLflow base image + tiny local Dockerfile (psycopg2-binary, boto3) | Official image lacks PG driver; build is 1 RUN line, base stays pinned |
| D-008-04 | MinIO bucket bootstrap via one-shot `minio-init` (mc alias + `mb --ignore-existing`) | Idempotent, no host-side tooling |
| D-008-05 | mlflow DB as separate PG database via one-shot init container | Keeps tracking data isolated from app data |
| D-008-06 | OTel collector receives OTLP (gRPC/HTTP) and re-exports Prometheus + debug; Prometheus scrapes collector only | Instrumentation lands FAZ 010; pipeline ready now |
| D-008-07 | Grafana on host port 3001 (3000 avoided), admin scout/scout-admin | Avoids macOS/other stack conflicts; dev-only creds |
| D-008-08 | `SC_OBJECT_STORE_*`, `SC_MODEL_REGISTRY_URI`, `SC_OTEL_EXPORTER_OTLP_ENDPOINT` added to Settings + `.env.example` | Config lives in app, not compose |
| D-008-09 | Makefile: `up` = full stack `--wait` (300s), `infra-ps`/`infra-logs` helpers | Fast day-to-day DX |

## 3. Implementation

### Stack (docker-compose.yml, `name: scout`)
| Service | Image | Ports (host) | Healthcheck |
|---------|-------|--------------|-------------|
| postgres | postgres:16-alpine | 5432 | pg_isready |
| redis | redis:7.4-alpine (AOF on) | 6379 | redis-cli ping |
| minio | minio/minio:RELEASE.2025-09-07T16-13-09Z | 9000/9001 | mc ready |
| minio-init | minio/mc:latest (one-shot) | – | exit 0 ⇒ buckets `scout-raw`, `mlflow-artifacts` exist |
| mlflow-db-init | postgres:16-alpine (one-shot) | – | exit 0 ⇒ DB `mlflow` exists |
| mlflow | `scout-mlflow:local` (build ./infra/mlflow) | 5000 | GET /health |
| otel-collector | otel/opentelemetry-collector-contrib:0.157.0 | 4317/4318/8889 | container start |
| prometheus | prom/prometheus:v3.5.0 | 9090 | /-/healthy |
| grafana | grafana/grafana:11.6.0 | 3001 | /api/health |

MLflow: backend store `postgresql+psycopg2://scout:scout@postgres:5432/mlflow`,
artifact root `s3://mlflow-artifacts/` via MinIO (MLFLOW_S3_ENDPOINT_URL).
All persistent state in named volumes.

### New / changed files
- `docker-compose.yml` — full stack (was: postgres only)
- `infra/mlflow/Dockerfile` — new; pinned base + psycopg2-binary + boto3
- `infra/otel-collector.yaml` — otlp (grpc/http) → debug + prometheus(:8889)
- `infra/prometheus.yml` — scrape otel-collector; scout-api job reserved (FAZ 010)
- `infra/grafana/provisioning/datasources/prometheus.yml` — default datasource
- `backend/src/scout/common/config.py` — `object_store_endpoint/access_key/secret_key/bucket_raw/bucket_mlflow`, `model_registry_uri` default `http://localhost:5000`, `otel_exporter_otlp_endpoint` default `http://localhost:4318`
- `.env.example` — SC_OBJECT_STORE_*, SC_MODEL_REGISTRY_URI, SC_OTEL_EXPORTER_OTLP_ENDPOINT
- `Makefile` — `up` (full stack --wait 300s), `infra-ps`, `infra-logs`

## 4. Validation

- `docker compose config --quiet` OK; 9 services rendered.
- `docker compose pull` — all tags resolved (verified manifests at research time).
- `docker compose up -d --wait` — all services healthy (mlflow health check:
  `starting` → `healthy` after server init).
- E2E smoke:
  - `GET :5000/health` → `"OK"`; experiments/search → 1 experiment.
  - Logged run `faz008-e2e` via python client: param/metric logged;
    artifact uploaded to `s3://mlflow-artifacts/.../artifact.txt` — file confirmed
    present in MinIO via `mc find local/mlflow-artifacts`.
  - `mc ls local` → `mlflow-artifacts/`, `scout-raw/`; `redis-cli ping` → PONG;
    PG databases: scout, mlflow, postgres, template*.
  - `GET :9090/-/healthy` → OK; `GET :3001/api/health` → ok;
    `GET :8889/metrics` → collector metrics served.
- Gates re-run after config change: ruff clean, mypy clean (32 files), **29 tests passed**.
- Config smoke: Settings loads with new fields and correct defaults.

### Issues found & fixed during VALIDATE
1. **MLflow container failed to start** — image has no ENTRYPOINT (CMD `python3`):
   `command: ["mlflow", "server", ...]` required. Verified `mlflow --version` inside image.
2. **ModuleNotFoundError: psycopg2** — official image lacks PG driver ⇒ local
   Dockerfile adds `psycopg2-binary`.
3. **NoCredentialsError on artifact upload** — boto3 missing ⇒ added to Dockerfile;
   upload verified via E2E run.

## 5. Self-Review Findings

| ID | Finding | Disposition |
|----|---------|-------------|
| SR-008-01 | MinIO image is archived on Docker Hub (pinned last Hub tag); newer builds only via dl.min.io/Quay | Pin stays; upgrade path documented in R2026-005 |
| SR-008-02 | Grafana/Prometheus dashboards not yet provisioned (only datasource) | FAZ 010 (Observability Foundation) |
| SR-008-03 | `mc` used inside minio container for healthcheck and init — relies on image bundled mc | Fine: single-source image, both confirmed running |
| SR-008-04 | Backend does not yet connect to MinIO/Redis/MLflow from code (only config) | By design; consumers arrive FAZ 009+ (raw store, registry, telemetry) |
| SR-008-05 | Dev credentials (scout/scout-*) are plaintext by design | Documented dev-only; secrets story is a later phase |
| SR-008-06 | Dockerfile build step is a new non-pull dependency for `make up` | Pinned base + single RUN layer; deterministic |

## 6. Risk Impact

- No new risks registered; no open critical/high changes.
- Support: FAZ 009 (Redis cache), FAZ 010 (OTel wiring), FAZ 023 (raw lake on MinIO),
  MLflow registry consumers — all now have local endpoints to target.

## 7. Metrics / Artifacts

- 9 services, 5 named volumes, 3 one-shot init containers.
- E2E proof: run `faz008-e2e` with artifact in MinIO (id a7a03216b139476f864c7e655761db44).
- Research: R2026-005 (image pinning & verification).
