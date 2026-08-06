# Local dev image: official MLflow + PostgreSQL driver (FAZ 008 infra).
# Base tag pinned per RESEARCH R2026-005 (verified 2026-08-05).
FROM ghcr.io/mlflow/mlflow:v3.2.0

RUN pip install --no-cache-dir "psycopg2-binary>=2.9,<3" "boto3>=1.34,<2"
