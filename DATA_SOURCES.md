# DATA_SOURCES

> Tracking/positional data is the platform's primary domain (charter + prior
> milestone decision). This ledger tracks candidate providers, licensing state,
> and integration phases. **No provider adapter ships before FAZ 019 licensing
> ledger and FAZ 021 ingestion contract.**

| Source | Type | Coverage (known) | Licensing status | Integration phase | Notes |
|--------|------|------------------|------------------|-------------------|-------|
| SkillCorner | Tracking/positional (broadcast-derived) | Major leagues; per-player kinematics | **unverified — FAZ 019** | FAZ 022+ (adapter pattern) | Cited in industry research R2026-001 |
| Second Spectrum | Tracking (stadium-installed) | US/top leagues | unverified | later | Licensing + contract specific |
| StatsBomb Open Data | Event + 360 (limited) | Selected competitions, open | CC BY-SA 4.0 (verify at FAZ 022) | FAZ 022 (open data first) | Explicitly an open-data adapter (official repo) |
| Stats Perform / Opta | Event | Major leagues | commercial, licence-bound | later | Used by competitors (R2026-001) |
| Football reference (transfermarkt-style) | Market/transfer metadata | Global | licencing/ToS risk | FAZ 073 | Revisit legality before scraping |

## Policy
1. Every ingested dataset requires: license/permitted-use, attribution string,
   export restriction flags, and a checksummed immutable payload (FAZ 019/023).
2. Open datasets ship first (StatsBomb) to exercise the provider-neutral adapter
   contract end-to-end.
3. Research for each candidate is recorded in RESEARCH_LOG with URL + access date.
4. No fabricated or unofficial "downloads" — binaries must come from the official
   distribution point.