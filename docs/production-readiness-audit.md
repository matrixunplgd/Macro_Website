# Production-readiness audit — 27 December 2026

## Scope and safety constraints

This audit is based on the current `main` branch. The scoring formulas and weights are intentionally unchanged. The trading horizon remains 2–5 days and the data budget remains $0/month. No paid data dependency is proposed.

## Confirmed findings

### 1. Live scoring is currently blocked by source coverage and approval

The scoring engine requires at least 70% weighted coverage before it publishes a total score (`backend/app/engine/scoring.py`). Missing components are not silently replaced with neutral values; this is the correct fail-closed behavior and should be preserved.

The current collector registry contains five connectors: CFTC, ECB, Bank of Canada, US Treasury and Japan MOF. BLS parsing is retained, but BLS ingestion is disabled because its series response does not carry exact observation-level release dates. Their actual coverage is much narrower than the eight-currency scoring universe:

- ECB supplies reference FX rates, not euro-area inflation, employment, GDP or policy-rate expectations.
- BLS supplies selected US CPI, unemployment and payroll series only.
- Bank of Canada supplies selected benchmark yields and the official target for the overnight rate (Valet series V39079); US Treasury and Japan MOF supply selected bond yields. This is still not a complete cross-country policy-rate/expectations dataset.
- CFTC supplies futures positioning; the USD series is explicitly treated as a dollar-index proxy and is not scored as direct USD positioning.
- No collector currently supplies the global equity, VIX and gold inputs required for the risk-regime calculation.
- No comprehensive official macro series coverage exists for GBP, CHF, CAD, AUD and NZD.

In `catalog.py`, only CFTC, ECB and synthetic demo data are approved by default. BLS, BoC, US Treasury and Japan MOF are intentionally unapproved pending terms review. Unapproved sources are excluded from scoring by `services/data.py`.

**Consequence:** with the current live collector set and source approvals, the weighted coverage gate will generally prevent production currency totals from being published. This is preferable to presenting fabricated or misleading scores.

### 2. Demo data must never be mixed into production

`collect_all()` deliberately skips real collection if demo series exist in the database. Demo data are synthetic. A production database must not be seeded with demo data. Keep this guard.

### 3. Publication-time accuracy needs improvement before expanding macro feeds

The BLS parser is retained, but ingestion is disabled because the selected public series response does not provide exact observation-level publication dates. Re-enable only after joining authoritative release timestamps and testing revisions and no-look-ahead behavior.

### 4. Scoring assumptions are not calibrated evidence

The scoring module itself describes its parameters as starting assumptions. The current weights (macro 40%, monetary 40%, sentiment 20%), 70% minimum coverage, history requirements and scanner thresholds have not been empirically calibrated in this audit. Preserve them until a separate, evidence-based calibration with out-of-sample validation is approved.

### 5. Currency table access is intentionally limited for visitors

The API returns detailed component scores, coverage, history and explanations only to signed-in users. The frontend displays the expanded component columns only when the API response is not limited. This is access-control behavior, not a missing-column bug for authenticated sessions.

## Required work before calling the system production-ready

1. Review and record reuse/redistribution terms for every official source before enabling its data in the public application.
2. Add free official macro collectors for the missing currency areas, with explicit indicator definitions, units, frequencies, release dates, revisions and source URLs.
3. Add official policy-rate histories and a clearly documented, reproducible free proxy for market-implied policy expectations. Do not label analyst estimates as market pricing.
4. Add validated global risk inputs (equity, volatility and gold) with timestamps and source attribution.
5. Replace estimated publication dates with actual release timestamps; add point-in-time tests for revisions and no-look-ahead behavior.
6. Add collector contract tests and integration tests that verify expected currency/indicator coverage, stale-data handling, source approval and failure isolation.
7. Run backend tests, frontend build and a clean Docker deployment against a disposable database before merging.

## Changes made in this pull request

- Repaired the malformed `.gitignore` so secrets, local databases, caches and build artifacts are ignored.
- No scoring formulas, weights, thresholds, database schema, existing production data or Docker volumes were changed.
- Added an official Bank of Canada target-overnight-rate parser (Valet V39079) with offline tests; the BoC source remains unapproved and therefore hidden from scoring/display until terms review.
- Added a coverage diagnostic endpoint and dashboard to show missing/stale inputs without changing weights.
- Latest prior CI run passed backend tests and frontend build; new BoC collector changes are awaiting the current CI run.
