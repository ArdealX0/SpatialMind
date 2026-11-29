"""Reproducible CPU-only profiling of supplied synthetic zone observations."""
import argparse
import cProfile
import hashlib
import io
import json
import platform
import pstats
import sqlite3
import statistics
import sys
import time
import tracemalloc

from .store import connect, zone_changes


def bounded_int(lower, upper):
    def parse(value):
        number = int(value)
        if not lower <= number <= upper:
            raise argparse.ArgumentTypeError(f"must be between {lower} and {upper}")
        return number
    return parse


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observations", type=bounded_int(10, 1_000_000), default=50_000)
    parser.add_argument("--repeats", type=bounded_int(1, 20), default=5)
    parser.add_argument("--profile", action="store_true", help="include cProfile top 15 cumulative stages")
    args = parser.parse_args(argv)
    db = connect(":memory:")
    try:
        input_hash = hashlib.sha256()
        def rows():
            for index in range(args.observations):
                row = ("synthetic", "object", index * 100, "supplied", f"zone_{index // 3 % 2}", None)
                input_hash.update(json.dumps(row, separators=(",", ":")).encode() + b"\n")
                yield row
        with db:
            db.executemany("INSERT INTO observations VALUES (?, ?, ?, ?, ?, ?)", rows())
        config = dict(confirm_observations=2, max_gap_ms=5000,
                      start_ms=(args.observations - 10) * 100,
                      end_ms=(args.observations - 1) * 100)
        def query():
            return zone_changes(db, "object", "synthetic", **config)
        expected = digest(query())
        samples = []
        for _ in range(args.repeats):
            start = time.perf_counter()
            result = query()
            samples.append(time.perf_counter() - start)
            if digest(result) != expected:
                raise RuntimeError("query output changed between repetitions")
        tracemalloc.start()
        try:
            memory_result = query()
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        if digest(memory_result) != expected:
            raise RuntimeError("memory run output changed")
        report = {
            "environment": {"python": sys.version, "platform": platform.platform(),
                            "sqlite": sqlite3.sqlite_version},
            "input": {"observations": args.observations, "sha256": input_hash.hexdigest(),
                      "source": "deterministic supplied synthetic observations; no perception model"},
            "config": config, "repeats": args.repeats,
            "seconds_samples": samples, "seconds_median": statistics.median(samples),
            "query_peak_traced_bytes": peak, "output_sha256": expected,
            "output_events": len(memory_result),
        }
        print(json.dumps(report, indent=2, sort_keys=True))
        if args.profile:
            profiler = cProfile.Profile()
            profiled_result = profiler.runcall(query)
            if digest(profiled_result) != expected:
                raise RuntimeError("profile output changed")
            output = io.StringIO()
            pstats.Stats(profiler, stream=output).strip_dirs().sort_stats("cumulative").print_stats(15)
            print(output.getvalue())
    finally:
        db.close()


if __name__ == "__main__":
    main()
