"""Audit trail (FAZ 015) — REQ-SEC-002.

Generic subsystem (domain-map §generic subsystems): append-only, tenant-scoped,
hash-chained audit events covering every consequential mutation. The store is
write-once by construction — the repository exposes record/list only — and the
SHA-256 chain makes any tamper provable via ``verify_chain``.
"""
