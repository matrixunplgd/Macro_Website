# Free official data-source rollout plan

**Status:** implementation plan; no new source is enabled by this document.  
**Operating constraint:** recurring data budget = USD 0/month.  
**Trading horizon:** 2–5 days.  
**Scoring policy:** preserve the current weights, coverage threshold, history requirements and pair-scanner thresholds. Missing or unlicensed inputs must remain unavailable, never be replaced with neutral values.

## 1. Current baseline

The automatic collector registry currently covers CFTC positioning, ECB reference FX rates, Bank of Canada benchmark yields, US Treasury yields, Japan Ministry of Finance yields and a limited BLS US labour/inflation set.

This is not yet a balanced macro dataset for all eight currencies. In particular, the existing ECB collector downloads FX reference rates, not euro-area inflation, employment or GDP. The BLS collector covers only the United States. Current yield collectors do not provide a complete, comparable policy-rate and 2-year-yield panel for all eight economies.

A successful collector run or a large row count is not evidence that a currency has sufficient macro coverage.

## 2. Priority source map

| Currency | Official institution to evaluate | First data families | Main implementation caveat |
|---|---|---|---|
| USD | BLS, BEA, Federal Reserve | CPI, unemployment, payrolls, GDP, policy rate | BLS publication dates must be exact; BEA revisions and release vintages matter. |
| EUR | Eurostat, ECB | HICP, unemployment, GDP, ECB policy rates | Euro-area aggregates and country aggregates must not be mixed. |
| GBP | ONS, Bank of England | CPI, employment, unemployment, GDP, Bank Rate | ONS series definitions and seasonal adjustments must be explicit. |
| JPY | Statistics Bureau of Japan, Cabinet Office, Bank of Japan | CPI, labour, GDP, policy rate | Monthly labour and quarterly GDP calendars differ; use release dates. |
| CHF | Federal Statistical Office, SECO, SNB | CPI, unemployment, GDP, policy rate | Swiss unemployment definitions differ from ILO unemployment; do not merge them. |
| CAD | Statistics Canada, Bank of Canada | CPI, employment, unemployment, GDP, policy rate | Distinguish monthly GDP from quarterly national accounts; preserve revisions. |
| AUD | Australian Bureau of Statistics, RBA | CPI, employment, unemployment, GDP, cash rate | CPI frequency and scope have changed over time; metadata must identify the measure. |
| NZD | Stats NZ, RBNZ | CPI, employment, unemployment, GDP, OCR | Many labour and CPI measures are quarterly; do not fabricate monthly observations. |

These are candidate official sources, not a declaration that their terms have been approved or that their endpoints have been validated.

## 3. Implementation order

### Phase A — metadata and point-in-time integrity
1. Add a source registry entry for each approved institution and document its official terms, attribution and redistribution conditions.
2. Record the exact series identifier, geography, unit, seasonal-adjustment status, frequency, reference period, publication timestamp and retrieval timestamp for every imported series.
3. Extend observation metadata to distinguish an actual publication date from an estimated date. Estimated dates must not enter release-sensitive backtests or the live scoring path.
4. Preserve revisions as new records and make historical queries return only the revision available at the requested as-of date.
5. Add parser fixtures from official sample responses and tests for missing values, revised observations, duplicate periods, unit changes and invalid geography.

### Phase B — macro coverage, one jurisdiction at a time
1. Start with Eurostat euro-area HICP, unemployment and GDP, after verifying the API response format and terms.
2. Add ONS UK CPI, labour-market and GDP series.
3. Add Statistics Canada and ABS / Stats NZ datasets.
4. Complete Switzerland and Japan with their national statistical offices.
5. Expand the existing US collector with official GDP and any missing labour/inflation measures.
6. Do not mark a source distributable until its terms have been reviewed and the source record has been explicitly approved.

### Phase C — monetary policy and risk inputs
1. Collect official current policy rates and effective dates for all eight central banks.
2. Keep official policy rates separate from market-implied expectations. Do not label manual estimates, broker forecasts or analyst consensus as market pricing.
3. Evaluate a documented, free source for rate expectations. If a reliable no-cost source cannot be used legally, show expectations as unavailable rather than fabricate them.
4. Add free, documented equity, volatility and gold proxies only after validating identifiers, timestamps and continuity. A missing risk input must produce an unknown/partial regime, not a guessed Risk-On or Risk-Off label.

## 4. Acceptance gates for every new collector

A collector is eligible for production use only when all of the following are true:

- The endpoint is official, stable enough for scheduled use and does not require a paid subscription or API key.
- Terms and redistribution rights have been reviewed; the source remains hidden until explicit approval.
- The series identifier, geography, unit, frequency and adjustment method are documented.
- Publication timestamps are sourced from an official release calendar or response metadata. Any estimate is clearly marked and excluded from point-in-time claims.
- Parsing is deterministic and covered by offline fixtures; the collector is idempotent and preserves revisions.
- Failure of this collector does not stop other collectors or erase the last successful data.
- Freshness and coverage are visible in the application.
- The full backend test suite and frontend production build pass.

## 5. Explicit non-goals

- No paid data provider, paid terminal, subscription or API-key dependency.
- No scraping that violates source terms.
- No synthetic values in production scoring.
- No automatic approval of source redistribution rights.
- No change to scoring weights, coverage gates, minimum history, scanner thresholds or the user's risk limits as part of data ingestion.
- No assumption that a proxy is equivalent to a direct currency measure. In particular, the CFTC ICE Dollar Index position remains contextual and is not scored as direct USD futures positioning.

## 6. Current release decision

**Not production-ready for a balanced eight-currency macro ranking.** The existing app can collect several useful market series and preserve incomplete coverage safely, but the official macro, central-bank and market-expectations inputs are not yet comparable across all eight currencies.

The next code change should implement and test one complete official source adapter end-to-end, including exact publication metadata and source approval controls, before scaling the pattern to other jurisdictions.


## Implementation status — Eurostat first adapter

- Added `backend/app/collectors/eurostat.py` with explicit Eurostat dataset identifiers and filters for euro-area HICP annual inflation (`prc_hicp_minr`), monthly unemployment (`une_rt_m`) and quarterly GDP growth (`namq_10_gdp`).
- Added a JSON-stat parser that preserves observation flags and monthly/quarterly reference periods.
- Registered Eurostat as a source with redistribution disabled by default.
- Added offline parser and safeguard tests.

**Deliberate ingestion gate:** Eurostat documents that its API serves the latest dataset version and does not provide historical dataset versioning. Its dataset-level `updated` timestamp is not a reliable release timestamp for each historical observation. Therefore this adapter is snapshot-only and is not registered in `COLLECTORS`; it cannot populate scoring observations or influence currency scores. Do not approve the source or wire it into scoring until an exact, auditable observation publication-date mapping (or a versioned point-in-time feed) is available.

This is required for the 2–5 day FX horizon: historical backtests must not see revised data before it was actually published.


## 6. Current implementation status and release gates (27 December 2026)

The following is the actual state of the repository, not a proposed or assumed integration.

| Currency | Automated production sources currently scheduled | Macro scoring history | Policy / expectations | Release gate |
|---|---|---|---|---|
| USD | CFTC positioning; US Treasury yield curve collector (source not approved for display) | BLS parser only; ingestion disabled until exact release dates are joined | No complete official policy/forward path collector | Add point-in-time CPI, labour and GDP releases; add approved policy-rate history |
| EUR | ECB reference FX rates | Eurostat parser only; snapshot is not persisted to scoring | No complete ECB policy-rate / OIS path collector | Add publication-date-safe HICP, labour and GDP plus policy-rate history |
| JPY | Japan MOF yield collector (source not approved for display) | None | None | Add dated official CPI, labour, GDP and BoJ policy-rate series |
| GBP | None | None | None | Add ONS release-dated macro series and BoE policy-rate history |
| CHF | None | None | None | Add FSO/SNB release-dated macro series and SNB policy-rate history |
| CAD | BoC benchmark-yield collector (source not approved for display) | None | None | Review Valet source permissions; add dated Statistics Canada macro and BoC policy rates |
| AUD | None | None | None | Add ABS release-dated macro series and RBA cash-rate history |
| NZD | None | None | None | Add Stats NZ release-dated macro series and RBNZ OCR history |

### What is now implemented

- `GET /api/v1/coverage` computes score readiness for all eight currencies from approved data as of the requested calculation date.
- The Data health page now shows each currency's total/macro/monetary/sentiment readiness and the history count, latest publication date, age and eligibility of each scoring macro indicator.
- The diagnostic calls the existing scoring functions without saving scores, changing weights, inventing observations or bypassing source approval.
- The backend test suite checks the empty-production-database case: missing inputs remain missing, no currency is falsely scoreable, and the existing 0.4 / 0.4 / 0.2 weights are unchanged.

### Data handling rules that remain mandatory

1. A reference period is not a publication date. Never assign an estimated release date to CPI, jobs or GDP and then feed it into a 2–5 day strategy.
2. A latest-snapshot API is useful for current descriptive research, but cannot by itself reconstruct what a trader knew on a historical date. Eurostat's current API documentation explicitly describes a latest-dataset service without version history; its APIs are free, but the existing adapter therefore remains outside scoring until a release-date/vintage-safe method is available.
3. No source is auto-approved merely because its API is free. Review the terms, source ownership, redistribution rights and required attribution before publishing data.
4. Market-implied policy expectations are a separate input from official macro releases. RateProbability remains a manual OIS cross-check; Polymarket remains disabled pending written data-use permission; Trading Economics remains excluded from the $0/month automated stack.
5. A currency score is not a recommendation. If the minimum coverage threshold is not met, the score must remain unavailable.

### Next implementation gates

- [ ] Obtain or implement exact publication-date mappings for the macro series of each central bank economy.
- [ ] Add and test official policy-rate history for all eight central banks.
- [ ] Add market-based forward/OIS pricing only from a provider whose API and redistribution terms permit this use.
- [ ] Review and document each official source's licence before changing its `redistribution_allowed` flag.
- [ ] Run the collectors against a clean production database, verify every currency's coverage endpoint, then review the first live scores before enabling automatic setup generation.

This release intentionally does not claim full eight-currency macro coverage. The new coverage endpoint makes the gaps visible so an empty score cannot be mistaken for a neutral or valid signal.


## Implementation status — BIS policy rates (27 December 2026)

- Added a scheduled BIS WS_CBPOL SDMX connector for daily official policy rates mapped to USD, EUR (euro area), JPY, GBP, CHF, CAD, AUD and NZD.
- Added an offline CSV parser test for all eight currency mappings, missing values, malformed schema and source registration.
- Registered the BIS permitted-use terms and required attribution; the source is enabled for scoring/display subject to attribution and no-extra-charge/no-endorsement conditions.
- Added a visible attribution statement to the Data Health page and README.
- Policy-rate effective/reference dates are not announcement timestamps. The BIS series is not used as a market-implied expected-rate/OIS series.

**Live validation gate:** the endpoint has not yet been successfully exercised by the application CI, and external monitoring has reported recent BIS API availability errors. The connector is therefore code-complete but not live-data-verified. Do not describe the policy-rate history as populated until a successful scheduled collection and per-currency freshness check are visible in /data-health.

**Remaining:** release-dated macro CPI/jobs/GDP histories across eight currencies; comparable 2Y yields; global equity/VIX/gold inputs; and market-implied OIS pricing with legally usable free data.
