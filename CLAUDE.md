# Inference Dashboard

Personal investing research dashboard mapping the AI inference scaling stack: its layers, the tickers in each, and live bottleneck signals. Not a brokerage UI: no portfolio tracking, intraday prices, auth or backtests.

- `uv run python -m unittest discover tests` runs the suite.
- `data/` is generated; never hand-edit it. `data/manual_estimates.json` and `data/exit_triggers_manual.json` are the exception: Alex's own input, never overwritten or regenerated.
- The curated stack (layers, players, signals) is authored in `jobs/seed.py` and nowhere else.
- Industry labels are plain functional terms under an AI lens (SanDisk is Memory & Storage, Dell is Servers). Alex rejected both GICS, which buried the thesis, and AI buzzwords on 2026-06-08; don't relitigate.
- Paid data sources (transcripts, SemiAnalysis Core, EOD Historical) are deferred by decision, not by oversight.
