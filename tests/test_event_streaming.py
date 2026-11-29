"""Large-history interval queries preserve complete event evidence."""
import unittest

from spatialmind.store import connect, zone_changes


class LargeHistoryEventTests(unittest.TestCase):
    def setUp(self):
        self.db = connect(":memory:")
        self.addCleanup(self.db.close)

    def test_narrow_interval_keeps_off_window_baseline_and_exact_confirmation(self):
        count = 30_000
        rows = [("recording", "item", t, "test item", "aisle", None)
                for t in range(count - 2)]
        rows.extend([
            ("recording", "item", count - 2, "test item", "shelf", None),
            ("recording", "item", count - 1, "test item", "shelf", None),
        ])
        with self.db:
            self.db.executemany("INSERT INTO observations VALUES (?, ?, ?, ?, ?, ?)", rows)

        before = self.db.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
        expected = [{
            "type": "ZONE_CHANGED", "video": "recording", "object_id": "item",
            "from_zone": "aisle", "to_zone": "shelf",
            "before_t_ms": count - 3, "after_t_ms": count - 2,
            "confirmed_t_ms": count - 1,
        }]
        self.assertEqual(zone_changes(
            self.db, "item", "recording", confirm_observations=2,
            max_gap_ms=1, start_ms=count - 1, end_ms=count - 1,
        ), expected)
        self.assertEqual(zone_changes(
            self.db, "item", "recording", confirm_observations=2,
            max_gap_ms=1, start_ms=count, end_ms=count,
        ), [])
        after = self.db.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
        self.assertEqual(after, before)

    def test_unknown_and_gap_near_interval_reset_long_prior_history(self):
        rows = [("recording", "item", t, "test item", "aisle", None)
                for t in range(10_000)]
        rows.extend([
            ("recording", "item", 10_000, "test item", "unknown", None),
            ("recording", "item", 10_001, "test item", "shelf", None),
            # A long gap breaks continuity, so this cannot confirm an aisle-to-shelf move.
            ("recording", "item", 20_000, "test item", "shelf", None),
            ("recording", "item", 20_001, "test item", "aisle", None),
            ("recording", "item", 20_002, "test item", "aisle", None),
        ])
        with self.db:
            self.db.executemany("INSERT INTO observations VALUES (?, ?, ?, ?, ?, ?)", rows)
        self.assertEqual(zone_changes(
            self.db, "item", "recording", confirm_observations=2,
            max_gap_ms=10, start_ms=10_000,
        ), [{
            "type": "ZONE_CHANGED", "video": "recording", "object_id": "item",
            "from_zone": "shelf", "to_zone": "aisle", "before_t_ms": 20_000,
            "after_t_ms": 20_001, "confirmed_t_ms": 20_002,
        }])


if __name__ == "__main__":
    unittest.main()
