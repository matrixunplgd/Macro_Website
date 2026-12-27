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
