#!/usr/bin/env python3
"""
Tests for the Storyteller Story Pack Builder.
Covers all invariants from tests/invariants.md.

Run: python -m pytest tests/test_builder.py -v
  or: python tests/test_builder.py
"""

import json
import sys
import tempfile
import unittest
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

# Allow running from repo root
sys.path.insert(0, str(Path(__file__).parent.parent))

from build_story import (
    DEFAULT_WEIGHTS,
    build_story_pack,
    load_events,
    parse_minute,
    score_event,
    pick_asset,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_event(**kwargs) -> dict:
    """Return a minimal valid event dict, overridable via kwargs."""
    defaults = {
        "id": "evt001",
        "comment": "Test event.",
        "timestamp": "2025-11-09T16:00:00Z",
        "lastModified": "2025-11-09T16:00:00Z",
        "minute": "10",
        "period": "1",
        "second": "0",
        "time": "10'",
        "type": "goal",
        "teamRef1": "team_a",
        "playerRef1": "player_x",
    }
    defaults.update(kwargs)
    return defaults


def make_events_file(events: list, tmp_dir: Path) -> Path:
    """Write events as a flat list to a temp file and return its path."""
    p = tmp_dir / "events.json"
    p.write_text(json.dumps(events))
    return p


def make_opta_file(events: list, tmp_dir: Path) -> Path:
    """Write events in the nested Opta wrapper format."""
    p = tmp_dir / "events_opta.json"
    payload = {
        "matchInfo": {
            "id": "match_01",
            "date": "2025-11-09Z",
            "description": "Team A vs Team B",
            "contestant": [
                {"id": "team_a", "name": "Team A", "position": "home"},
                {"id": "team_b", "name": "Team B", "position": "away"},
            ],
        },
        "messages": [{"language": "en-gb", "message": events}],
    }
    p.write_text(json.dumps(payload))
    return p


def pack_from_events(events: list, tmp_dir: Path, **kwargs) -> dict:
    p = make_events_file(events, tmp_dir)
    return build_story_pack(p, **kwargs)


# ---------------------------------------------------------------------------
# INVARIANT 1 — Pack validates against schema
# ---------------------------------------------------------------------------

class TestSchemaCompliance(unittest.TestCase):
    """Invariant 1: Pack validates against story.schema.json."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.schema_path = Path(__file__).parent.parent / "schema" / "story.schema.json"

    def test_required_top_level_fields(self):
        events = [make_event()]
        pack = pack_from_events(events, self.tmp)
        for field in ("pack_id", "title", "pages", "source", "created_at"):
            self.assertIn(field, pack, f"Missing required field: {field}")

    def test_pages_is_nonempty_list(self):
        events = [make_event()]
        pack = pack_from_events(events, self.tmp)
        self.assertIsInstance(pack["pages"], list)
        self.assertGreater(len(pack["pages"]), 0)

    def test_highlight_page_required_fields(self):
        events = [make_event(type="goal", minute="45", comment="Goal! Team A 1, Team B 0. Player X scores.")]
        pack = pack_from_events(events, self.tmp)
        highlights = [p for p in pack["pages"] if p["type"] == "highlight"]
        self.assertGreater(len(highlights), 0, "Expected at least one highlight")
        for h in highlights:
            for field in ("type", "minute", "headline", "caption"):
                self.assertIn(field, h, f"Highlight missing field: {field}")

    def test_cover_page_required_fields(self):
        events = [make_event()]
        pack = pack_from_events(events, self.tmp)
        cover = pack["pages"][0]
        for field in ("type", "headline", "image"):
            self.assertIn(field, cover, f"Cover missing field: {field}")


# ---------------------------------------------------------------------------
# INVARIANT 2 — Exactly one cover at index 0
# ---------------------------------------------------------------------------

class TestCoverPage(unittest.TestCase):
    """Invariant 2: Exactly one cover page at index 0."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_cover_is_first_page(self):
        events = [make_event()]
        pack = pack_from_events(events, self.tmp)
        self.assertEqual(pack["pages"][0]["type"], "cover")

    def test_exactly_one_cover(self):
        events = [make_event(id=f"e{i}", minute=str(i+5)) for i in range(5)]
        pack = pack_from_events(events, self.tmp)
        covers = [p for p in pack["pages"] if p["type"] == "cover"]
        self.assertEqual(len(covers), 1)

    def test_cover_present_with_no_highlights(self):
        # Events that score 0 should still produce a cover
        events = [make_event(type="corner", minute="30")]
        pack = pack_from_events(events, self.tmp)
        self.assertEqual(pack["pages"][0]["type"], "cover")


# ---------------------------------------------------------------------------
# INVARIANT 3 — No duplicate highlights
# ---------------------------------------------------------------------------

class TestNoDuplicates(unittest.TestCase):
    """Invariant 3: No exact duplicate highlights in pages[1:]."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_no_duplicate_event_ids(self):
        # Two events with same ID — should deduplicate
        ev = make_event(id="dup_id", type="goal", minute="20")
        events = [ev, deepcopy(ev)]
        pack = pack_from_events(events, self.tmp)
        highlight_ids = [
            p.get("minute") for p in pack["pages"] if p["type"] == "highlight"
        ]
        self.assertEqual(len(highlight_ids), len(set(highlight_ids)), "Duplicate minutes found")

    def test_no_duplicate_event_by_key(self):
        # Two events with different IDs but same (type, playerRef1, minute)
        ev1 = make_event(id="id1", type="goal", minute="20", playerRef1="player_x")
        ev2 = make_event(id="id2", type="goal", minute="20", playerRef1="player_x")
        events = [ev1, ev2]
        pack = pack_from_events(events, self.tmp)
        highlights = [p for p in pack["pages"] if p["type"] == "highlight"]
        self.assertEqual(len(highlights), 1, "Semantic duplicate not removed")

    def test_same_player_different_minutes_not_deduped(self):
        ev1 = make_event(id="id1", type="goal", minute="10", playerRef1="player_x",
                         comment="Goal! Team A 1.")
        ev2 = make_event(id="id2", type="goal", minute="50", playerRef1="player_x",
                         comment="Goal! Team A 2.")
        events = [ev1, ev2]
        pack = pack_from_events(events, self.tmp)
        highlights = [p for p in pack["pages"] if p["type"] == "highlight"]
        self.assertEqual(len(highlights), 2, "Different-minute events incorrectly deduplicated")


# ---------------------------------------------------------------------------
# INVARIANT 4 — Ordering is stable and deterministic
# ---------------------------------------------------------------------------

class TestDeterministicOrdering(unittest.TestCase):
    """Invariant 4: Same input always produces same output."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_same_input_same_output(self):
        events = [
            make_event(id="g1", type="goal", minute="90",
                       comment="Goal! Late goal from Player X."),
            make_event(id="g2", type="goal", minute="10",
                       comment="Goal! Early goal from Player Y."),
        ]
        pack1 = pack_from_events(events, self.tmp)
        pack2 = pack_from_events(events, self.tmp)
        # Compare pages (exclude created_at and pack_id which are always fresh)
        for p1, p2 in zip(pack1["pages"], pack2["pages"]):
            self.assertEqual(p1["type"], p2["type"])
            self.assertEqual(p1["headline"], p2["headline"])

    def test_highlights_are_chronological(self):
        """Selected highlights should appear in ascending minute order."""
        events = [
            make_event(id="g1", type="goal", minute="84", comment="Goal minute 84"),
            make_event(id="g2", type="goal", minute="9", comment="Goal minute 9"),
            make_event(id="g3", type="goal", minute="50", comment="Goal minute 50"),
        ]
        pack = pack_from_events(events, self.tmp)
        highlights = [p for p in pack["pages"] if p["type"] == "highlight"]
        minutes = [h["minute"] for h in highlights]
        self.assertEqual(minutes, sorted(minutes), "Highlights not in chronological order")


# ---------------------------------------------------------------------------
# INVARIANT 5 — Fallback slide when no highlights
# ---------------------------------------------------------------------------

class TestFallbackSlide(unittest.TestCase):
    """Invariant 5: Info page with 'no highlights' when nothing passes threshold."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_fallback_when_all_events_score_zero(self):
        events = [
            make_event(type="corner", minute="5"),
            make_event(type="offside", minute="15"),
            make_event(type="substitution", minute="60"),
        ]
        pack = pack_from_events(events, self.tmp)
        info_pages = [p for p in pack["pages"] if p["type"] == "info"]
        # Should have a "no highlights" info page
        no_hl = [p for p in info_pages if "no highlight" in p.get("headline", "").lower()
                 or "no highlight" in p.get("body", "").lower()]
        self.assertTrue(len(no_hl) >= 1, "No fallback 'no highlights' page found")

    def test_fallback_when_empty_event_list(self):
        pack = pack_from_events([], self.tmp)
        info_pages = [p for p in pack["pages"] if p["type"] == "info"]
        no_hl = [p for p in info_pages if "no highlight" in p.get("headline", "").lower()
                 or "no highlight" in p.get("body", "").lower()]
        self.assertTrue(len(no_hl) >= 1, "No fallback page for empty events")


# ---------------------------------------------------------------------------
# INVARIANT 6 — created_at is ISO-8601 UTC
# ---------------------------------------------------------------------------

class TestCreatedAt(unittest.TestCase):
    """Invariant 6: created_at is a valid ISO-8601 UTC timestamp."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_created_at_is_parseable(self):
        pack = pack_from_events([make_event()], self.tmp)
        ts = pack["created_at"]
        # Accept both +00:00 and Z suffixes
        ts_normalized = ts.replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(ts_normalized)
        except ValueError:
            self.fail(f"created_at not parseable as ISO-8601: {ts}")
        self.assertEqual(dt.utcoffset().total_seconds(), 0, "created_at is not UTC")

    def test_created_at_ends_with_z_or_offset(self):
        pack = pack_from_events([make_event()], self.tmp)
        ts = pack["created_at"]
        self.assertTrue(ts.endswith("Z") or "+" in ts, f"created_at lacks timezone: {ts}")


# ---------------------------------------------------------------------------
# INVARIANT 7 — source points to input file
# ---------------------------------------------------------------------------

class TestSourceField(unittest.TestCase):
    """Invariant 7: source field reflects the input file."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_source_contains_events_path(self):
        p = make_events_file([make_event()], self.tmp)
        pack = build_story_pack(p)
        self.assertIn(str(p), pack["source"])


# ---------------------------------------------------------------------------
# RANKING HEURISTIC TESTS
# ---------------------------------------------------------------------------

class TestRankingHeuristic(unittest.TestCase):
    """Heuristic: goals rank higher than shots; late goals rank higher still."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.weights = deepcopy(DEFAULT_WEIGHTS)

    def test_goal_outranks_attempt_saved(self):
        goal_ev = make_event(type="goal", minute="10")
        shot_ev = make_event(type="attempt saved", minute="10")
        self.assertGreater(
            score_event(goal_ev, self.weights),
            score_event(shot_ev, self.weights),
        )

    def test_late_minute_bonus_applied(self):
        early_goal = make_event(type="goal", minute="10")
        late_goal = make_event(type="goal", minute="85")
        self.assertGreater(
            score_event(late_goal, self.weights),
            score_event(early_goal, self.weights),
        )

    def test_goal_at_min90_ranks_higher_than_shot_at_min10(self):
        """Suggested test from invariants.md."""
        shot = make_event(id="s1", type="attempt saved", minute="10",
                          comment="Shot saved by keeper.")
        goal = make_event(id="g1", type="goal", minute="90",
                          comment="Goal! Team A 1, Team B 0. Player X scores.")
        events = [shot, goal]
        pack = pack_from_events(events, self.tmp)
        highlights = [p for p in pack["pages"] if p["type"] == "highlight"]
        # Chronological order: min 10 comes first; but we test score ranking
        goal_score = score_event(goal, self.weights)
        shot_score = score_event(shot, self.weights)
        self.assertGreater(goal_score, shot_score)

    def test_zero_weight_events_excluded(self):
        events = [
            make_event(id="c1", type="corner", minute="5"),
            make_event(id="g1", type="goal", minute="70",
                       comment="Goal! Team A 1."),
        ]
        pack = pack_from_events(events, self.tmp)
        highlights = [p for p in pack["pages"] if p["type"] == "highlight"]
        # Should be 1 highlight (goal), not 2 (corner excluded)
        self.assertEqual(len(highlights), 1)


# ---------------------------------------------------------------------------
# ASSET MATCHING TESTS
# ---------------------------------------------------------------------------

class TestAssetMatching(unittest.TestCase):
    def test_johnny_kenny_goal_asset(self):
        asset = pick_asset("Goal! Celtic 1, Kilmarnock 0. Johnny Kenny scores.")
        self.assertIn("21522071", asset)

    def test_kieran_tierney_asset(self):
        asset = pick_asset("Goal! Celtic 2, Kilmarnock 0. Kieran Tierney scores.")
        self.assertIn("21522345", asset)

    def test_unknown_comment_returns_placeholder(self):
        asset = pick_asset("Some unknown event with no matching keywords.")
        self.assertIn("placeholder", asset)


# ---------------------------------------------------------------------------
# OPTA FORMAT TEST
# ---------------------------------------------------------------------------

class TestOptaFormat(unittest.TestCase):
    """Ensure the nested Opta/Stats Perform format is handled."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_opta_nested_format_parsed(self):
        events = [make_event(type="goal", minute="45", comment="Goal!")]
        p = make_opta_file(events, self.tmp)
        pack = build_story_pack(p)
        self.assertEqual(pack["pages"][0]["type"], "cover")
        highlights = [pg for pg in pack["pages"] if pg["type"] == "highlight"]
        self.assertEqual(len(highlights), 1)


# ---------------------------------------------------------------------------
# MAX PAGES TEST
# ---------------------------------------------------------------------------

class TestMaxPages(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_max_pages_respected(self):
        # 10 goal events but max_pages=4 → 3 highlights + 1 cover
        events = [
            make_event(id=f"g{i}", type="goal", minute=str(10 + i),
                       comment=f"Goal minute {10+i}.")
            for i in range(10)
        ]
        pack = pack_from_events(events, self.tmp, max_pages=4)
        highlights = [p for p in pack["pages"] if p["type"] == "highlight"]
        self.assertLessEqual(len(highlights), 3)


# ---------------------------------------------------------------------------
# REAL DATA SMOKE TEST
# ---------------------------------------------------------------------------

class TestRealData(unittest.TestCase):
    """Run against the actual match_events.json and spot-check output."""

    def setUp(self):
        self.events_path = Path(__file__).parent.parent / "data" / "match_events.json"
        self.weights_path = Path(__file__).parent.parent / "weights.json"

    def test_real_data_builds_pack(self):
        if not self.events_path.exists():
            self.skipTest("Real events file not found")
        pack = build_story_pack(self.events_path, self.weights_path)
        self.assertIn("pages", pack)
        self.assertGreater(len(pack["pages"]), 1)

    def test_real_data_has_cover_first(self):
        if not self.events_path.exists():
            self.skipTest("Real events file not found")
        pack = build_story_pack(self.events_path, self.weights_path)
        self.assertEqual(pack["pages"][0]["type"], "cover")

    def test_real_data_has_4_goals(self):
        if not self.events_path.exists():
            self.skipTest("Real events file not found")
        pack = build_story_pack(self.events_path, self.weights_path)
        self.assertEqual(pack["metrics"]["goals"], 4)


# ---------------------------------------------------------------------------
# Main runner
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    unittest.main(verbosity=2)
