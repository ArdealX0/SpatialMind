"""Command-line interface for SpatialMind's recording-scoped memory."""
import argparse
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from .store import (
    connect, history, ingest, last_seen, validate_event_interval, validate_event_options,
    zone_changes, snapshot, validate_snapshot_options,
)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, help="SQLite database path")
    sub = parser.add_subparsers(dest="command", required=True)
    ingest_parser = sub.add_parser("ingest", help="atomically ingest JSONL observations")
    ingest_parser.add_argument("file", type=Path)
    for command, description in (
        ("last-seen", "retrieve an object's last observed position"),
        ("history", "retrieve an object's observations in timestamp order"),
        ("zone-changes", "retrieve observed zone differences for one object"),
    ):
        query = sub.add_parser(command, help=description)
        query.add_argument("object_id")
        query.add_argument("--video", help="source recording ID")
        if command == "zone-changes":
            query.add_argument("--confirm-observations", type=int, default=2,
                               help="consecutive target observations required (default: 2)")
            query.add_argument("--max-gap-ms", type=int, default=5000,
                               help="maximum adjacent observation gap in ms (default: 5000)")
            query.add_argument("--start-ms", type=int,
                               help="inclusive minimum confirmation time in video milliseconds")
            query.add_argument("--end-ms", type=int,
                               help="inclusive maximum confirmation time in video milliseconds")
    scene = sub.add_parser("snapshot", help="retrieve last-observed object evidence at a video time")
    scene.add_argument("--video", required=True, help="source recording ID")
    scene.add_argument("--at-ms", required=True, type=int, help="inclusive source-video timestamp")
    args = parser.parse_args(argv)
    try:
        event_options = {}
        if args.command == "zone-changes":
            validate_event_options(args.confirm_observations, args.max_gap_ms)
            validate_event_interval(args.start_ms, args.end_ms)
            event_options = dict(confirm_observations=args.confirm_observations,
                                 max_gap_ms=args.max_gap_ms,
                                 start_ms=args.start_ms, end_ms=args.end_ms)
        if args.command == "snapshot":
            validate_snapshot_options(args.video, args.at_ms)
        if args.command == "ingest":
            connection = connect(args.db)
        else:
            # Escape filename delimiters before adding SQLite's read-only mode.
            try:
                database_path = Path(args.db).resolve()
            except RuntimeError as exc:
                raise OSError(str(exc)) from exc
            database_uri = database_path.as_uri() + "?mode=ro"
            connection = sqlite3.connect(database_uri, uri=True)
            connection.row_factory = sqlite3.Row
        with closing(connection) as db:
            if args.command == "ingest":
                with args.file.open("rb") as stream:
                    result = ingest(db, stream)
            elif args.command == "snapshot":
                result = snapshot(db, args.video, args.at_ms)
            else:
                lookup = {
                    "history": history,
                    "last-seen": last_seen,
                    "zone-changes": zone_changes,
                }[args.command]
                result = lookup(db, args.object_id, args.video, **event_options)
                if result is None or (args.command == "history" and not result):
                    print("no matching observation", file=sys.stderr)
                    return 1
    except (ValueError, OSError, sqlite3.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
