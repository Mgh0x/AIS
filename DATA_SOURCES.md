# DATA_SOURCES

> Tracking/positional data is the platform's primary domain (charter + prior
> milestone decision). This ledger tracks candidate providers, licensing state,
> and integration phases. **No provider adapter ships before FAZ 019 licensing
> ledger and FAZ 021 ingestion contract.**

| Source | Type | Coverage (known) | Licensing status | Integration phase | Notes |
|--------|------|------------------|------------------|-------------------|-------|
| SkillCorner | Tracking/positional (broadcast-derived) | Major leagues; per-player kinematics | **unverified — FAZ 019** | FAZ 022+ (adapter pattern) | Cited in industry research R2026-001 |
| Wyscout public dataset | Event (public sample) | Selected competitions | **CC BY 4.0** (figshare, verified R2026-021, accessed 2026-08-07) | FAZ 022+ (option set) | Cleanest license surveyed; not wired yet |
| Second Spectrum | Tracking (stadium-installed) | US/top leagues | unverified | later | Licensing + contract specific |
| StatsBomb Open Data | Event + 360 (limited) | Selected competitions, open | **custom user agreement** — the repo's `LICENSE.pdf` governs (installation/use implies acceptance, attribution recorded, redistribution restricted); the circulating "CC BY-SA 4.0" is a community label, **not** the governing license. Research/commercial-product (derived-metrics) purposes permitted as seeded; **commercial distribution and export axes unverified → fail-closed** until the FAZ 022 adapter re-verifies (verification_ref R2026-021) | FAZ 022 (open data first) | Explicitly an open-data adapter (official repo); registered + verified in seed since FAZ 021 |
| Stats Perform / Opta | Event | Major leagues | commercial, licence-bound | later | Used by competitors (R2026-001) |
| Football reference (transfermarkt-style) | Market/transfer metadata | Global | licencing/ToS risk | FAZ 073 | Revisit legality before scraping |

## Policy
1. Every ingested dataset requires: license/permitted-use, attribution string,
   export restriction flags, and a checksummed immutable payload (FAZ 019/023).
2. Open datasets ship first (StatsBomb) to exercise the provider-neutral adapter
   contract end-to-end (FAZ 021 proved the contract on a local mirror of
   StatsBomb-shaped reference bytes; the real network adapter is FAZ 022).
3. Research for each candidate is recorded in RESEARCH_LOG with URL + access date
   (R2026-021 for the 2026-08-07 re-verification) — license claims are taken
   from the provider's own distribution document, never from secondary labels.
4. No fabricated or unofficial "downloads" — binaries must come from the official
   distribution point. No provider bytes are stored in this repository; all
   fixtures are synthetic (FAZ 021).