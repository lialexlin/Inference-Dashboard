from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from jobs import bottleneck, refresh, scoring, seed
from jobs.sources import capital_iq, prices, transcripts, us_universe

REPO_DATA = Path(__file__).resolve().parent.parent / "data"
SKIP_ALL_BUT_CIQ_AND_PRICES = [
    "--skip-rss", "--skip-edgar", "--skip-scoring", "--skip-bottleneck",
    "--skip-openrouter", "--skip-exit-triggers", "--skip-transcripts",
    "--skip-narrative", "--skip-tw-universe", "--skip-us-universe",
]


class RefreshKeepsPriorData(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="refresh-test-")
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        for name in ("layers.json", "players.json", "signals.json"):
            shutil.copy(REPO_DATA / name, self.tmp / name)
        players = json.loads((self.tmp / "players.json").read_text(encoding="utf-8"))
        self.a, self.b = [p["ticker"] for p in players][:2]
        mapping = {self.a: {"company_id": 1}, self.b: {"company_id": 2}}
        (self.tmp / "ciq_mapping.json").write_text(json.dumps(mapping), encoding="utf-8")
        prior = {t: {"long_name": t, "ciq": {"revenue_yoy": 0.5}} for t in (self.a, self.b)}
        prior["GONE"] = {"long_name": "dropped from PLAYERS", "ciq": {"revenue_yoy": 9.9}}
        (self.tmp / "fundamentals.json").write_text(json.dumps(prior), encoding="utf-8")
        (self.tmp / "prices.json").write_text(json.dumps({self.a: {"close": 7.0}, self.b: {"close": 8.0}}), encoding="utf-8")

    def _run(self, ciq_result, price_result=None, mapping=None):
        if mapping is not None:
            (self.tmp / "ciq_mapping.json").write_text(json.dumps(mapping), encoding="utf-8")
        if price_result is None:
            price_result = prices.PriceResult(
                prices={t: {"close": 1.0} for t in (self.a, self.b)},
                fundamentals={t: {"long_name": t + " Inc"} for t in (self.a, self.b)},
            )
        argv = ["refresh", "--tickers", f"{self.a},{self.b}", *SKIP_ALL_BUT_CIQ_AND_PRICES]
        with mock.patch.object(refresh, "DATA", self.tmp), \
             mock.patch.object(capital_iq, "fetch", return_value=ciq_result), \
             mock.patch.object(prices, "fetch", return_value=price_result), \
             mock.patch.object(sys, "argv", argv):
            self.assertEqual(refresh.main(), 0)
        load = lambda n: json.loads((self.tmp / n).read_text(encoding="utf-8"))
        return load("fundamentals.json"), load("prices.json"), load("meta.json")

    def test_failed_login_keeps_every_prior_block(self):
        failed = capital_iq.CIQResult(errors={"__connection__": "Incorrect username or password"})
        fund, _, meta = self._run(failed)
        for t in (self.a, self.b):
            self.assertEqual(fund[t]["ciq"]["revenue_yoy"], 0.5, t)
            self.assertEqual(fund[t]["long_name"], t + " Inc", "yfinance part must still refresh")
        self.assertIn("ciq", meta["broken_stages"])

    def test_partial_fetch_refreshes_some_and_keeps_the_rest(self):
        partial = capital_iq.CIQResult(snapshot={self.a: {"revenue_yoy": 0.9}}, errors={self.b: "timeout"})
        fund, _, meta = self._run(partial)
        self.assertEqual(fund[self.a]["ciq"], {"revenue_yoy": 0.9})
        self.assertEqual(fund[self.b]["ciq"]["revenue_yoy"], 0.5)
        self.assertNotIn("broken_stages", meta)

    def test_untracked_or_unmapped_ticker_loses_its_block(self):
        failed = capital_iq.CIQResult(errors={"__connection__": "x"})
        fund, _, _ = self._run(failed, mapping={self.a: {"company_id": 1}, self.b: {"company_id": None}})
        self.assertNotIn("ciq", fund.get("GONE", {}))
        self.assertNotIn("ciq", fund[self.b])
        self.assertEqual(fund[self.a]["ciq"]["revenue_yoy"], 0.5)

    def test_blocked_yahoo_keeps_prior_prices_and_names(self):
        blocked = prices.PriceResult(errors={self.a: "no history", self.b: "no history"})
        fund, px, meta = self._run(capital_iq.CIQResult(snapshot={}), price_result=blocked)
        self.assertEqual(px[self.a], {"close": 7.0})
        self.assertEqual(fund[self.b]["long_name"], self.b)
        self.assertIn("prices", meta["broken_stages"])


class BrokenStages(unittest.TestCase):
    STARTED = "2026-11-13T00:00:00+00:00"
    NOW = "2026-11-13T00:05:00+00:00"
    EARLIER = "2026-11-12T00:05:00+00:00"

    def test_rules(self):
        down = {"ok": 0, "errors": {"__stage__": "403"}, "ts": self.NOW}
        sources = {
            "ciq": {"ok": 0, "errors": {"__connection__": "bad login"}, "ts": self.NOW},
            "prices": {"ok": 61, "errors": {"6967.T": "delisted"}, "ts": self.NOW},
            "transcripts": {"ok": 0, "errors": {"MU": "301", "AMD": "301"}, "ts": self.NOW},
            "scoring": {"ok": 0, "errors": {"__stage__": "old"}, "ts": self.EARLIER},
            "tw_universe": down,
            "us_universe": down,
        }
        prev = {"us_universe": {"ok": 0, "errors": {"__stage__": "403"}}}
        broken = refresh.broken_stages(sources, prev, self.STARTED)
        self.assertEqual(set(broken), {"ciq", "transcripts", "us_universe"},
                         "per-item noise, carried-forward blocks and a first flaky failure stay green")


class ScoringWithoutCiq(unittest.TestCase):

    def test_compute_on_prices_only(self):
        load = lambda n: json.loads((REPO_DATA / n).read_text(encoding="utf-8"))
        fund = {t: {k: v for k, v in f.items() if k != "ciq"}
                for t, f in load("fundamentals.json").items()}
        scores, _status = scoring.compute(
            layers=load("layers.json"), players=load("players.json"),
            fundamentals=fund, prices=load("prices.json"), history={},
            signals=load("signals.json"), manual={},
        )
        self.assertTrue(scores)


class BottleneckSkipsUndatedSignals(unittest.TestCase):

    def test_undated_signals_are_skipped(self):
        layers = [{"id": "gpu"}]
        for date in (None, "", "not-a-date"):
            bottleneck.compute(layers, [{"date": date, "layer_ids": ["gpu"]}], {}, [])
        bottleneck.compute(layers, [{"layer_ids": ["gpu"]}], {}, [])


class CuratedSignalsSurvive(unittest.TestCase):
    def test_no_curated_id_looks_discovered(self):
        clashes = [s["id"] for s in seed.SIGNALS if s["id"].startswith(refresh.DISCOVERED_PREFIXES)]
        self.assertEqual(clashes, [], "a refresh would treat these as discovered and drop them")


class AlexFilesSurvive(unittest.TestCase):

    def test_seed_and_refresh_leave_them_byte_identical(self):
        with tempfile.TemporaryDirectory(prefix="refresh-test-") as d:
            data = Path(d) / "data"
            shutil.copytree(REPO_DATA, data, ignore=shutil.ignore_patterns("transcripts"))
            mine = {
                "manual_estimates.json": b'{"NVDA": {"fwd_eps_curr": 1}}',
                "exit_triggers_manual.json": b'{"taiwan_state": "amber", "taiwan_note": "mine"}',
            }
            for name, body in mine.items():
                (data / name).write_bytes(body)
            skip = [f"--skip-{s}" for s in ("ciq", "prices", "rss", "edgar", "transcripts",
                                            "narrative", "openrouter", "tw-universe", "us-universe")]
            with mock.patch.object(seed, "DATA", data), \
                 mock.patch.object(seed, "CONTENT", Path(d) / "content"), \
                 mock.patch.object(refresh, "DATA", data), \
                 mock.patch("builtins.print"):
                with mock.patch.object(sys, "argv", ["seed"]):
                    seed.main()
                with mock.patch.object(sys, "argv", ["refresh", *skip]):
                    self.assertEqual(refresh.main(), 0)
            for name, body in mine.items():
                self.assertEqual((data / name).read_bytes(), body, name)
            meta = json.loads((data / "meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["sources"]["exit_triggers"]["states"]["taiwan"], "amber",
                             "the stages that read these files must have run")


class TranscriptsAreWrittenOnce(unittest.TestCase):
    def test_a_call_already_on_disk_is_never_rewritten(self):
        probe = mock.Mock(status_code=302, headers={"Location": "/transcript/5"})
        page = mock.Mock(status_code=200, text='<table><div class="info-item"><span class="label">Date</span>'
                         '<span class="value">2999-01-02</span></div></table>')
        session = mock.Mock(headers={})
        session.get.side_effect = lambda url, **kw: probe if url.endswith("/MU") else page
        with tempfile.TemporaryDirectory(prefix="refresh-test-") as d:
            kept = Path(d) / "MU-5.json"
            kept.write_bytes(b"as first written")
            with mock.patch("requests.Session", return_value=session):
                result = transcripts.fetch(["MU"], data_dir=Path(d), sleep_between=0)
            self.assertEqual(kept.read_bytes(), b"as first written")
            self.assertEqual(result.cached, ["MU"])


class UsScreener(unittest.TestCase):
    def _fetch(self, *pages):
        with mock.patch("yfinance.screen", side_effect=pages):
            return us_universe._fetch_screener()

    def test_reads_every_page_and_keeps_companies_above_the_cut(self):
        out = self._fetch(
            {"total": 4, "quotes": [{"symbol": "BRK-B", "longName": "Berkshire", "marketCap": 1e12},
                                    {"symbol": "WFC-PC", "longName": "Wells Fargo", "marketCap": 1e11}]},
            {"total": 4, "quotes": [{"symbol": "SMALL", "longName": "Small", "marketCap": 2e9},
                                    {"symbol": "SYM", "shortName": "Symbotic", "marketCap": 2e10}]},
        )
        self.assertEqual([(u["symbol"], u["name"]) for u in out], [("BRK-B", "Berkshire"), ("SYM", "Symbotic")])

    def test_a_short_read_fails_the_stage(self):
        with self.assertRaises(RuntimeError):
            self._fetch({"total": 2, "quotes": [{"symbol": "AAPL", "marketCap": 4e12}]},
                        {"total": 2, "quotes": []})


if __name__ == "__main__":
    unittest.main()
