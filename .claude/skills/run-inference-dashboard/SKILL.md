---
name: run-inference-dashboard
description: Run, serve, launch, screenshot, or smoke-test the Inference Stack Dashboard. Use when asked to start the dashboard, verify the site renders, confirm a front-end change works in a real browser, screenshot the layer/movers pages, or check that the scheduled data refresh didn't break any page. Drives headless Chrome over every page and asserts each rendered its data.
---

# Run the Inference Stack Dashboard

```bash
uv run .claude/skills/run-inference-dashboard/smoke.py
```

Takes about a minute and needs uv and an installed Google Chrome (Playwright comes from the script's own header, so there is no `playwright install` step). Without system Chrome, run `uv run --with playwright playwright install chromium` and drop `channel="chrome"` (untested). Screenshots land in `screenshots/` beside it: **look at them**, since a page can pass every assertion and still look wrong. Run it after `uv run python -m jobs.refresh` too, to catch data that committed cleanly but broke a page.

To cover a new page, add a `Page` to `PAGES` whose ready selector exists only after the data has rendered, with minimum counts for what it must show. A movers page with 0 rows means that universe stage failed or went stale (see `data/meta.json`); `stock-tsm` needs TSM in `data/players.json`.

Alex starts the site with `launch.command` / `launch.cmd` and runs a full refresh with `refresh.command` / `refresh.cmd`. After editing JS or CSS, hard-reload: the static server sends no cache headers.
