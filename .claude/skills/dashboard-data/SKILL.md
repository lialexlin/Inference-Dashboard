---
name: dashboard-data
description: Change the Inference Dashboard's data layer — add a stack layer, a player ticker, a curated signal or an RSS feed; understand which field comes from yfinance vs Capital IQ and why; debug a refresh, a CI run, or an industry label. Use before editing anything under jobs/ or data/, and when a refresh or GitHub Actions run produced wrong or missing data.
---

# Dashboard data layer

`jobs/refresh.py` runs the pipeline into `data/*.json`, which the pages read directly, so its shape is the contract.

## Which source owns which field

Capital IQ (`jobs/sources/capital_iq.py`) owns trailing multiples and their eight-year history, margins, growth, returns and USD fundamentals, because they are audit-grade and consistent across markets. yfinance (`jobs/sources/prices.py`) owns daily prices and everything forward-looking (forward P/E, targets, analyst counts, earnings dates): the Capital IQ subscription has no forward estimates and does not serve daily history at scale. Capital IQ has no reporting-currency column, so a player's `country` in `PLAYERS` sets its currency; a country missing from `COUNTRY_TO_CURRENCY` reports as USD. The data-item IDs in the queries come from the `sp-capiq` skill in axiom-plugins.

Two inputs are not refreshed: `data/filing_summaries.json` stopped growing when its claude.ai routine was paused in May 2026, and hand-written entries in `data/cross_quarter.json` (no `auto_generated` flag) always win over generated ones.

## Adding things

- **Layer:** `jobs/seed.py` (`LAYERS`, `LAYER_CONTENT`) and `LAYER_KEYWORDS` in `jobs/transform.py`; run `uv run python -m jobs.seed`.
- **Player:** `PLAYERS` in `jobs/seed.py`, where `country` sets the reporting currency; a US filer also goes in `CIK_MAP` (`jobs/sources/edgar.py`). Then `uv run python -m jobs.seed --refresh-ciq-mapping` (unresolved: `CIQ_OVERRIDES`) and refresh.
- **Curated signal:** `SIGNALS` in `jobs/seed.py`. **RSS feed:** `FEEDS` in `jobs/sources/rss.py`.

## A failed or red run

`data/meta.json` › `broken_stages` names the stages that failed. Every stage keeps its prior output on failure so the others still publish, and the workflow's last step (`jobs.refresh --check`) turns the run red; read that step's annotations rather than re-running it. A failed Capital IQ login in CI means the repo secrets `SF_ACCOUNT`, `SF_USER` and `SF_PASS` are missing or stale: Doppler `inference-dashboard/prd` is their source of truth, so re-sync each one with `doppler secrets get <NAME> --plain | gh secret set <NAME>`.

The Taiwan and US universe stages refuse a sparse result and keep the prior file, so skewed medians never ship. For Taiwan in CI the cause is almost always the source throttling GitHub's IPs, and a local refresh fixes it. The 09:00 UTC run leaves hours after the Taiwan close because TPEx quotes lag TWSE.

The US universe comes from Yahoo's screener through yfinance. It replaced Nasdaq's screener, which since 17 December 2026 leaves scripts hanging on any network and answers only a real browser, so don't go back to it. Yahoo's screen filters on the listed class's market cap while the quote carries the whole company's, so the query asks from $1B and the $10B cut is made on the quote; asking from $10B drops names such as Symbotic and TPG.

## Pushing after the cloud refresh

The workflow commits `data/` to main on its own schedule, so a same-day push from the laptop rejects and `git pull --rebase` conflicts on `data/meta.json` and `data/prices.json`. Local data is normally the superset, especially after a local Capital IQ run: `git checkout --theirs data/meta.json data/prices.json`, then `git rebase --continue`.
