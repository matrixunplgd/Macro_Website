# Market-implied rates and macro-provider review

**Decision date:** 27 December 2026  
**Constraint:** recurring budget USD 0/month  
**Trading horizon:** 2–5 days

## Executive decision

Use three distinct layers and never blend their meaning:

1. **Official macro and policy data** — the authoritative record of what happened and what central banks decided.
2. **Tradable market pricing (OIS / futures)** — the market-implied path for policy rates. This is the preferred expectation input.
3. **Prediction-market odds and analyst consensus** — supplementary sentiment/context, not a substitute for OIS.

A pure Polymarket response parser and a research page are present, but automated collection is disabled pending written data-use permission. It is excluded from the existing scoring engine and its weights.

## Provider review

| Provider | What it offers | Cost / access finding | Decision |
|---|---|---|---|
| Polymarket | Event markets with outcome prices, volume and liquidity; public Gamma read API | Read API is documented, but current Terms restrict automated extraction and use/distribution by capital-markets clients or market-data distributors absent written agreement | Parser/tests and link only; automated collection disabled pending written permission |
| RateProbability | Meeting-by-meeting policy paths derived from OIS; probabilities, expected rate levels and net basis-point pricing | Free plan: six banks (Fed, ECB, BoJ, BoE, BoC, RBA), data refreshed 3 times daily. Trader plan adds RBNZ and SNB and more frequent updates; displayed price USD 22/month | Use as a manual cross-check in research; no scraping or automated ingestion without a documented public API and permission |
| Trading Economics | Historical macro indicators, forecasts, yields, FX and economic calendar with actual / previous / consensus | API requires a subscription key. Published pricing shows a USD 49 trial week and Standard at USD 199/month; trial is not a free recurring plan | Do not make it a runtime dependency under the USD 0 budget. Manual/private-use imports remain unpublished |
| Official statistical agencies | CPI, labour, GDP, national accounts and publication calendars | Generally free public datasets/APIs; terms and series metadata vary by institution | Primary production source, one jurisdiction at a time |
| Central-bank websites / OIS data portals | Official policy decisions and sometimes official money-market statistics | Official rates are free; complete cross-currency OIS curves may not be | Official policy rate is separate from expected policy path |

## Polymarket implementation

- Reads active events from the public Gamma API (/events) with no trading credentials.
- Identifies events only when exactly one of the eight central banks is recognized.
- Parses JSON-encoded outcomes and outcomePrices arrays by matching indices.
- Stores hike / cut / hold probabilities and liquidity as separate Series kinds, not as expected_rate or policy_rate.
- Keeps only the nearest upcoming decision event per currency for the daily snapshot.
- Missing or ambiguous markets remain null; they are never converted to 0%.
- The feed is registered with redistribution disabled. An administrator must review the provider's current terms before making this data visible to users.
- Prediction-market odds can be thin, event-specific, binary, or mutually exclusive; liquidity, event wording, resolution rules and the market's end date must be checked. These odds are not an OIS curve and must not be interpreted as a bank forecast.
- Endpoint after source approval: GET /api/v1/rate-pricing.

The current implementation is a daily snapshot, not a historical price-series reconstruction. It is not used in macro, monetary, sentiment or pair scores.

## RateProbability integration decision

RateProbability explicitly describes its estimates as OIS-derived market pricing, not forecasts. It provides a useful benchmark for next-meeting probabilities and the 12-month path. Its free tier covers six central banks and refreshes three times daily; the RBNZ and SNB are listed in the paid Trader tier.

No documented public API suitable for an unattended free collector was identified in the reviewed public material. The project therefore records RateProbability as a human verification source rather than scraping its website, copying values into production automatically, or pretending that a page scrape is a licensed feed.

Research link: https://rateprobability.com/central-banks/

## Trading Economics integration decision

Trading Economics offers a broad calendar and historical macro API, including actual, previous and consensus fields. Its API documentation requires authentication with an API key. Published pricing lists a paid trial and a paid Standard subscription, so it does not satisfy the project's zero recurring budget.

Do not put a Trading Economics key in the repository, frontend bundle, logs, or public environment. Do not automate browser scraping as a workaround. If the budget changes later, add it behind a server-side optional adapter, with source attribution, caching, quotas, and a separate licence review. Existing pasted Trading Economics data remains private-use-only and must not be published or scored.

Research links:
- https://docs.tradingeconomics.com/get_started/
- https://tradingeconomics.com/api/pricing.aspx

## How to use these sources in the 2–5 day FX workflow

- Compare the **official current rate** with **OIS-implied next-meeting and 3–12 month paths**.
- Treat the OIS path as market pricing, not the expected truth.
- Use Polymarket only as a supplementary crowd-conviction / event-sentiment check. A disagreement with OIS is a reason to inspect liquidity, market wording and the underlying catalyst, not to average the two probabilities.
- Use Trading Economics website pages only as a research cross-check unless a paid, licensed API is deliberately adopted.
- Require actual vs consensus and publication timestamps for macro releases. Never infer a release time from the reference month.
- Preserve missing coverage. Do not assign neutral scores to unavailable inputs.

## Current limitations

- Polymarket event coverage is not guaranteed for every central bank or meeting. It will frequently be null for CHF, NZD, or less liquid decisions.
- The connector stores only the nearest active event's daily probabilities and aggregate liquidity; it does not yet persist event IDs, market slugs, resolution-source text, bid/ask spreads, or intraday history.
- RateProbability has no automated adapter in this release.
- Trading Economics has no automated adapter because the API is paid.
- This provider work does not complete the official macro data coverage for all eight currencies.
