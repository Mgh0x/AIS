"""Player identity layer (BC-4, FAZ 018).

The identity model is the shared currency between Reality-provider rows: a
canonical ``Player`` (owned by BC-2 today, formally BC-4 home ``domain/players``
from FAZ 018) plus the identity attachments — aliases, provider bridges,
historical club memberships and per-field confidence — and the deterministic-
guarded duplicate-resolution layer the whole platform's "one player, one row"
guarantee depends on. See ``identity.py`` for the matching/scoring rules;
``entities.py`` for the value objects.
"""
