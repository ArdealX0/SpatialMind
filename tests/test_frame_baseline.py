"""Contract tests for the independent latest-frame baseline and comparison."""
import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from spatialmind.frame_baseline import compare_cases, latest_frame_answer, run_comparison

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "examples/evaluation_set.json"
FROZEN_SHA256 = "27860bc7c4b37702c6f9169a441ec5187e17855f1db3dbab5737c13a928a2403"


def outcome(status, evidence=None):
    return {"status": status, "evidence": evidence}


class LatestFrameBaselineTests(unittest.TestCase):
    def test_last_seen_uses_only_global_latest_timestamp(self):
        rows = [
            {"video": "opaque", "object_id": "object", "t_ms": 20, "label": "cup", "zone": "east"},
            {"video": "opaque", "object_id": "object", "t_ms": 10, "label": "cup", "zone": "west"},
            {"video": "opaque", "object_id": "other", "t_ms": 30, "label": "plate", "zone": "north"},
        ]
        answer = latest_frame_answer(rows, 'Where was "object" last seen?', "opaque")
        self.assertEqual(answer["status"], "evidence_missing")
        self.assertIsNone(answer["evidence"])
        answer = latest_frame_answer(rows[:2], 'Where was "object" last seen?', "opaque")
        self.assertEqual(answer["status"], "answered")
        self.assertEqual(answer["evidence"], rows[0])

    def test_zone_change_is_unsupported_and_video_isolation_holds(self):
        rows = [
            {"video": "other_video", "object_id": "same", "t_ms": 100, "label": "cup", "zone": "west"},
            {"video": "target", "object_id": "same", "t_ms": 1, "label": "cup", "zone": "east"},
        ]
        answer = latest_frame_answer(rows, 'Where was "same" last seen?', "target")
        self.assertEqual(answer["status"], "answered")
        self.assertEqual(answer["evidence"], rows[1])
        self.assertEqual(latest_frame_answer(rows, 'Show zone changes for "same"', "target")["status"],
                         "unsupported")

    def test_compare_counts_four_verdicts_and_keeps_denominator(self):
        cases = [
            {"case_id": "mw", "prompt": "p", "expected_status": "answered", "expected_evidence": {"x": 1}},
            {"case_id": "fw", "prompt": "p", "expected_status": "answered", "expected_evidence": {"x": 2}},
            {"case_id": "bc", "prompt": "p", "expected_status": "unsupported", "expected_evidence": None},
            {"case_id": "bw", "prompt": "p", "expected_status": "answered", "expected_evidence": {"x": 3}},
        ]
        memory = [outcome("answered", {"x": 1}), outcome("answered", {"x": 9}),
                  outcome("unsupported"), outcome("answered", {"x": 0})]
        frames = [outcome("answered", {"x": 0}), outcome("answered", {"x": 2}),
                  outcome("unsupported"), outcome("unsupported")]
        result = compare_cases(cases, memory, frames)
        self.assertEqual(result["outcomes"], {"memory_win": 1, "frame_win": 1, "both_correct": 1, "both_wrong": 1})
        self.assertEqual(result["memory"]["total"], 4)
        self.assertEqual(result["memory"]["total"] - result["memory"]["correct"], 2)
        self.assertEqual(result["frame"]["total"] - result["frame"]["correct"], 2)

    def test_boolean_is_not_integer_and_lengths_must_match(self):
        cases = [{"case_id": "a", "prompt": "p", "expected_status": "answered", "expected_evidence": 1}]
        result = compare_cases(cases, [outcome("answered", True)], [outcome("answered", 1)])
        self.assertEqual(result["memory"]["correct"], 0)
        self.assertEqual(result["frame"]["correct"], 1)
        with self.assertRaises((ValueError, TypeError)):
            compare_cases(cases, [outcome("answered", 1)], [])


class FrameBaselineFixtureTests(unittest.TestCase):
    def test_frozen_fixture_and_each_split_match_all(self):
        raw = FIXTURE.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), FROZEN_SHA256)
        all_result = run_comparison(FIXTURE)
        dev = run_comparison(FIXTURE, split="dev")
        test = run_comparison(FIXTURE, split="test")
        self.assertEqual(dev["overall"], all_result["splits"]["dev"])
        self.assertEqual(test["overall"], all_result["splits"]["test"])
        self.assertEqual(all_result["overall"]["memory"]["total"], sum(len(s["query_cases"]) for s in json.loads(raw)["sessions"]))
        self.assertEqual(run_comparison(FIXTURE, split="all"), all_result)

    def test_cli_no_writes_and_error_is_atomic(self):
        before = FIXTURE.read_bytes()
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            bad.write_text("{}", encoding="utf-8")
            command = [sys.executable, "-S", "-m", "spatialmind.frame_baseline", str(bad)]
            failed = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=10)
            self.assertEqual(failed.returncode, 2)
            self.assertEqual(failed.stdout, "")
            self.assertTrue(failed.stderr)
            command = [sys.executable, "-S", "-m", "spatialmind.frame_baseline", str(FIXTURE)]
            good = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=10)
            self.assertEqual(good.returncode, 0, good.stderr)
            self.assertEqual(json.loads(good.stdout)["overall"]["memory"]["total"], 15)
            bad_digest = [sys.executable, "-S", "-m", "spatialmind.frame_baseline",
                          str(FIXTURE), "--expected-sha256", "0" * 64]
            rejected = subprocess.run(bad_digest, cwd=ROOT, capture_output=True, text=True, timeout=10)
            self.assertEqual(rejected.returncode, 2)
            self.assertEqual(rejected.stdout, "")
            self.assertTrue(rejected.stderr)
            self.assertEqual(bad.read_text(encoding="utf-8"), "{}")
        self.assertEqual(FIXTURE.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
