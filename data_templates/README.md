Une ligne par valeur. Dates au format AAAA-MM-JJ ; `at_utc` au format 2026-01-15T13:30:00Z.

- observations : indicator = cpi_yoy, unemployment, jobs_change, gdp_qoq ou gdp_yoy. period = période mesurée, published = date de publication.
- series : kind = yield_2y, yield_10y, policy_rate, expected_rate, equity, vix, gold, cot_net ou fx. key = devise, paire (fx) ou GLOBAL (equity, vix, gold).
- events : importance = high, medium ou low ; category = rate, cpi, jobs, gdp ou other.
- bank_updates : stance = Hawkish, Neutral ou Dovish.


### Expected policy rates / OIS (manual input only)

`series.csv` also accepts `kind=expected_rate`. Use `key` as the currency and `day` as the date the market quote was observed. `value` is the implied policy-rate level in percent per annum for the selected horizon (the current scoring engine interprets it as a three-month-ahead level). Do not enter a probability, basis-point change, analyst forecast or the current official policy rate in this field.

Only enter an OIS-derived market quote if the provider, timestamp, instrument, horizon and terms are documented. The RateProbability website is currently a manual cross-check, not an automated feed. Do not scrape it. If a valid OIS quote is unavailable, leave `expected_rate` absent; missing expectations remain missing and do not become zero.

Example header:

`kind,key,day,value`

For a private/manual CSV import, approve the `manual` source only after confirming the right to use the data. Do not publish private-use-only provider data.
