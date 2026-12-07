"""The synthetic profiling harness reports reproducible results without timing gates."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ProfileEventsTests(unittest.TestCase):
    def run_profile(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "spatialmind.profile_events", *map(str, args)],
            cwd=ROOT, capture_output=True, text=True, timeout=30,
        )

    def test_small_run_reports_deterministic_input_and_output_hashes(self):
        first = self.run_profile("--observations", 1000, "--repeats", 2)
        second = self.run_profile("--observations", 1000, "--repeats", 2)
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(second.returncode, 0, second.stderr)
        a, b = json.loads(first.stdout), json.loads(second.stdout)
        self.assertEqual(a["input"], b["input"])
        self.assertEqual(a["output_sha256"], b["output_sha256"])
        self.assertEqual(a["input"]["observations"], 1000)
        self.assertEqual(a["repeats"], 2)
        self.assertEqual(len(a["seconds_samples"]), 2)
        for digest in (a["input"]["sha256"], a["output_sha256"]):
            self.assertEqual(len(digest), 64)
            int(digest, 16)
        self.assertGreaterEqual(a["query_peak_traced_bytes"], 0)
        self.assertEqual(a["config"]["start_ms"], 99_000)
        self.assertEqual(a["config"]["end_ms"], 99_900)

    def test_input_bounds_are_enforced(self):
        for args in (("--observations", 9), ("--observations", 1_000_001),
                     ("--repeats", 0), ("--repeats", 21)):
            with self.subTest(args=args):
                result = self.run_profile(*args)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertIn("between", result.stderr)


if __name__ == "__main__":
    unittest.main()
