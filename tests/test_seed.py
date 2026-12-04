"""A layer or player is authored in several places; a half-added one renders
blank or loses a data source without any error.

Run: uv run python -m unittest discover tests
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

from jobs import seed, transform

DATA = Path(__file__).resolve().parent.parent / "data"


def _load(name: str):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


class SeedIsComplete(unittest.TestCase):
    def test_every_layer_has_copy_and_keywords(self):
        ids = {layer["id"] for layer in seed.LAYERS}
        self.assertEqual(set(seed.LAYER_CONTENT), ids, "jobs/seed.py LAYER_CONTENT")
        self.assertEqual(set(transform.LAYER_KEYWORDS), ids, "jobs/transform.py LAYER_KEYWORDS")

    def test_players_json_is_the_seeded_roster(self):
        self.assertEqual(_load("players.json"), seed.PLAYERS, "edit PLAYERS, then run `python -m jobs.seed`")

    def test_every_player_was_resolved_against_capital_iq(self):
        missing = {p["ticker"] for p in seed.PLAYERS} - set(_load("ciq_mapping.json"))
        self.assertEqual(missing, set(), "run `python -m jobs.seed --refresh-ciq-mapping`")


if __name__ == "__main__":
    unittest.main()
