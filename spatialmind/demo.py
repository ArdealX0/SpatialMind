"""Run a self-contained, authored synthetic observation replay demonstration."""
from contextlib import closing
import hashlib
from http.client import HTTPConnection
import io
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from threading import Thread

from .adapter import ReplayAdapter
from .api import make_server
from .queries import answer
from .store import connect, history, ingest, snapshot


def _serialize(rows):
    return b"".join((json.dumps(row, ensure_ascii=False, sort_keys=True,
                               separators=(",", ":")) + "\n").encode("utf-8")
                    for row in rows)


def _observations():
    def row(video, object_id, t_ms, label, zone, tracklet_id=None):
        value = dict(video=video, object_id=object_id, t_ms=t_ms, label=label, zone=zone)
        if tracklet_id is not None:
            value["tracklet_id"] = tracklet_id
        return value
    return [
        row("demo_recording", "bottle_01", 1000, "blue bottle", "desk", "track_before"),
        row("demo_recording", "bottle_01", 2000, "blue bottle", "shelf", "track_after"),
        row("demo_recording", "bottle_01", 3000, "blue bottle", "shelf", "track_after"),
        row("demo_recording", "mug_01", 2000, "mug", "unknown"),
        row("other_recording", "bottle_01", 9000, "blue bottle", "cabinet"),
    ]


def _require(checks, name, condition):
    if not condition:
        raise RuntimeError("demo check failed: " + name)
    checks[name] = True


def run_demo():
    """Return verified deterministic results; remove all temporary resources."""
    rows = _observations()
    source = _serialize(rows)
    checks = {}
    with TemporaryDirectory(prefix="spatialmind-demo-") as directory:
        source_path = Path(directory) / "source.jsonl"
        database = Path(directory) / "memory.sqlite"
        source_path.write_bytes(source)
        replayed = list(ReplayAdapter(source_path).observations())
        _require(checks, "replay_matches_source", replayed == rows)
        replay_bytes = _serialize(replayed)
        with closing(connect(database)) as db:
            first = ingest(db, io.BytesIO(replay_bytes))
            repeat = ingest(db, io.BytesIO(replay_bytes))
        _require(checks, "first_ingest_exact", first == {"inserted": 5, "unchanged": 0})
        _require(checks, "repeat_ingest_exact", repeat == {"inserted": 0, "unchanged": 5})
        uri = database.resolve().as_uri() + "?mode=ro"
        prompt = 'Where was "bottle_01" last seen?'
        with closing(sqlite3.connect(uri, uri=True)) as db:
            db.row_factory = sqlite3.Row
            persisted = [dict(row) for row in db.execute(
                "SELECT video, object_id, t_ms, label, zone, tracklet_id "
                "FROM observations ORDER BY video, object_id, t_ms")]
            expected_persisted = sorted(
                [dict(row, tracklet_id=row.get("tracklet_id")) for row in rows],
                key=lambda row: (row["video"], row["object_id"], row["t_ms"]))
            _require(checks, "read_only_reopen_persistence", persisted == expected_persisted)
            results = {
                "last_seen": answer(db, prompt, "demo_recording"),
                "history": history(db, "bottle_01", "demo_recording"),
                "zone_changes": answer(db, 'Show zone changes for "bottle_01" between 3000 and 3000 ms', "demo_recording"),
                "snapshot_before": snapshot(db, "demo_recording", 1500),
                "snapshot_after": snapshot(db, "demo_recording", 3000),
                "missing": answer(db, 'Where was "missing_01" last seen?', "demo_recording"),
                "unsupported": answer(db, "Predict the bottle's current location", "demo_recording"),
            }
        expected_last = {"status": "answered", "query": {"operation": "last_seen", "parameters": {"video": "demo_recording", "object_id": "bottle_01"}}, "evidence": rows[2]}
        _require(checks, "last_seen_recording_scoped", results["last_seen"] == expected_last)
        _require(checks, "history_across_tracklets", results["history"] == rows[:3])
        expected_event = {"type": "ZONE_CHANGED", "video": "demo_recording", "object_id": "bottle_01", "from_zone": "desk", "to_zone": "shelf", "before_t_ms": 1000, "after_t_ms": 2000, "confirmed_t_ms": 3000}
        expected_changes = {"status": "answered", "query": {"operation": "zone_changes", "parameters": {"video": "demo_recording", "object_id": "bottle_01", "start_ms": 3000, "end_ms": 3000}}, "evidence": [expected_event]}
        _require(checks, "confirmed_event_in_interval", results["zone_changes"] == expected_changes)
        for name, at_ms, objects in (
            ("snapshot_before", 1500, [{"age_ms": 500, "observation": rows[0]}]),
            ("snapshot_after", 3000, [{"age_ms": 0, "observation": rows[2]}, {"age_ms": 1000, "observation": rows[3]}]),
        ):
            _require(checks, name, results[name] == {"video": "demo_recording", "at_ms": at_ms, "semantics": "last_observed", "objects": objects})
        _require(checks, "missing_evidence", results["missing"] == {"status": "evidence_missing", "query": {"operation": "last_seen", "parameters": {"video": "demo_recording", "object_id": "missing_01"}}, "evidence": None})
        _require(checks, "unsupported_pattern", results["unsupported"] == {"status": "unsupported", "reason": "unsupported_pattern"})
        server = make_server(database, 0)
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        started = False
        connection = None
        try:
            thread.start()
            started = True
            connection = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            connection.request("POST", "/query", body=json.dumps({"video": "demo_recording", "prompt": prompt}).encode("utf-8"), headers={"Content-Type": "application/json"})
            response = connection.getresponse()
            api = {"status_code": response.status, "result": json.loads(response.read())}
            _require(checks, "http_roundtrip", api == {"status_code": 200, "result": expected_last})
        finally:
            if connection is not None:
                connection.close()
            if started:
                server.shutdown()
            server.server_close()
            if started:
                thread.join(timeout=5)
                if thread.is_alive():
                    raise RuntimeError("demo server did not stop")
        _require(checks, "server_stopped", not thread.is_alive())
    return {"provenance": {"kind": "authored_synthetic_observations", "media_used": False, "model_used": False}, "source_sha256": hashlib.sha256(source).hexdigest(), "source_observations": rows, "replay": {"observations": len(replayed)}, "ingest": {"first": first, "repeat": repeat}, "results": results, "api": api, "checks": checks}


def main(argv=None):
    arguments = sys.argv[1:] if argv is None else argv
    if arguments == ["--help"]:
        print("usage: python -S -m spatialmind.demo\nRun the authored synthetic replay demo; no configuration is required.")
        return 0
    if arguments:
        print("error: demo takes no arguments", file=sys.stderr)
        return 2
    try:
        result = run_demo()
        output = json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2)
    except Exception as exc:
        print("error: demo failed: " + type(exc).__name__, file=sys.stderr)
        return 2
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
