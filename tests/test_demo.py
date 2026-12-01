"""End-to-end checks for the synthetic replay demonstration."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from spatialmind.demo import run_demo


ROOT = Path(__file__).resolve().parents[1]


class DemoTests(unittest.TestCase):
    def test_run_demo_reports_real_replay_persistence_queries_and_http_evidence(self):
        result = run_demo()
        rows = result["source_observations"]
        self.assertEqual(result["provenance"], {
            "kind": "authored_synthetic_observations", "media_used": False,
            "model_used": False,
        })
        self.assertEqual(result["source_sha256"], hashlib.sha256(
            b"".join((json.dumps(row, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":")) + "\n").encode() for row in rows)
        ).hexdigest())
        self.assertEqual(len(rows), 5)
        self.assertEqual(result["replay"], {"observations": 5})
        self.assertEqual(result["ingest"], {
            "first": {"inserted": 5, "unchanged": 0},
            "repeat": {"inserted": 0, "unchanged": 5},
        })
        results = result["results"]
        self.assertEqual(results["last_seen"]["evidence"], rows[2])
        self.assertEqual(results["history"], rows[:3])
        self.assertEqual(results["zone_changes"]["evidence"], [{
            "type": "ZONE_CHANGED", "video": "demo_recording", "object_id": "bottle_01",
            "from_zone": "desk", "to_zone": "shelf", "before_t_ms": 1000,
            "after_t_ms": 2000, "confirmed_t_ms": 3000,
        }])
        self.assertEqual(results["snapshot_before"]["objects"][0]["observation"], rows[0])
        self.assertEqual(results["snapshot_after"]["objects"], [
            {"age_ms": 0, "observation": rows[2]},
            {"age_ms": 1000, "observation": rows[3]},
        ])
        self.assertEqual(results["missing"]["status"], "evidence_missing")
        self.assertEqual(results["unsupported"]["status"], "unsupported")
        self.assertEqual(result["api"]["status_code"], 200)
        self.assertEqual(result["api"]["result"], results["last_seen"])
        self.assertTrue(result["checks"])
        self.assertTrue(all(result["checks"].values()))

    def test_noarg_stdlib_cli_is_deterministic_and_leaves_caller_directory_clean(self):
        with tempfile.TemporaryDirectory() as workdir:
            env = os.environ.copy()
            env["PYTHONPATH"] = str(ROOT)
            env["TMPDIR"] = workdir
            command = [sys.executable, "-S", "-m", "spatialmind.demo"]
            first = subprocess.run(command, cwd=workdir, env=env, text=True,
                                   capture_output=True, timeout=20)
            second = subprocess.run(command, cwd=workdir, env=env, text=True,
                                    capture_output=True, timeout=20)
            self.assertEqual(first.returncode, 0, first.stderr)
            self.assertEqual(second.returncode, 0, second.stderr)
            self.assertEqual(first.stderr, "")
            self.assertEqual(first.stdout, second.stdout)
            output = json.loads(first.stdout)
            self.assertEqual(output["ingest"]["first"], {"inserted": 5, "unchanged": 0})
            self.assertEqual(output["api"]["status_code"], 200)
            self.assertEqual(list(Path(workdir).iterdir()), [])

    def test_failure_is_nonzero_silent_on_stdout_and_cleans_temporary_resources(self):
        with tempfile.TemporaryDirectory() as workdir:
            env = os.environ.copy()
            env["PYTHONPATH"] = str(ROOT)
            env["TMPDIR"] = workdir
            code = (
                "from unittest.mock import patch; import spatialmind.demo as d; "
                "p=patch('spatialmind.demo.make_server', side_effect=OSError('forced')); "
                "p.start(); raise SystemExit(d.main([]))"
            )
            result = subprocess.run([sys.executable, "-S", "-c", code], cwd=workdir,
                                    env=env, text=True, capture_output=True, timeout=20)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
            self.assertIn("error: demo failed: OSError", result.stderr)
            self.assertEqual(list(Path(workdir).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
