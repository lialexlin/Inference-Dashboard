---
name: dashboard-data
description: Change the Inference Dashboard's data layer — add a stack layer, a player ticker, a curated signal or an RSS feed; understand which field comes from yfinance vs Capital IQ and why; debug a refresh, a CI run, or an industry label. Use before editing anything under jobs/ or data/, and when a refresh or GitHub Actions run produced wrong or missing data.
---

# Dashboard data layer

`jobs/refresh.py` runs the pipeline into `data/*.json`, which the pages read directly, so its shape is the contract. Sources are in `jobs/sources/` (`capital_iq.py` trailing multiples and fundamentals, `prices.py` yfinance prices and forward data, `us_universe.py` and `tw_universe.py` movers and industry labels); `jobs/scoring.py`, `jobs/bottleneck.py` and `jobs/exit_triggers.py` derive from them. Each module's docstring and comments give its reasons and quirks.

## Adding things

- **Layer:** `jobs/seed.py` (`LAYERS`, `LAYER_CONTENT`) and `LAYER_KEYWORDS` in `jobs/transform.py`; run `uv run python -m jobs.seed`.
- **Player:** `PLAYERS` in `jobs/seed.py`, where `country` sets the reporting currency; a US filer also goes in `CIK_MAP` (`jobs/sources/edgar.py`). Then `uv run python -m jobs.seed --refresh-ciq-mapping` (unresolved: `CIQ_OVERRIDES`) and refresh.
- **Curated signal:** `SIGNALS` in `jobs/seed.py`. **RSS feed:** `FEEDS` in `jobs/sources/rss.py`.

## A failed or red run

`data/meta.json` › `broken_stages` names the stages that failed. For CI, including a failed Capital IQ login, read the comments in `.github/workflows/refresh.yml`.

## Pushing after the cloud refresh

The workflow commits `data/` to main on its own schedule, so a same-day push from the laptop rejects and `git pull --rebase` conflicts on `data/meta.json` and `data/prices.json`. Local data is normally the superset, especially after a local Capital IQ run: `git checkout --theirs data/meta.json data/prices.json`, then `git rebase --continue`.
