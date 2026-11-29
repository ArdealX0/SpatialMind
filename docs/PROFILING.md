# Profiling supplied zone observations

Run from the repository root with Python 3.11 or newer; no dependencies, video,
network, GPU, or perception model are required:

```sh
python -m spatialmind.profile_events --observations 50000 --repeats 5
python -m spatialmind.profile_events --observations 50000 --repeats 5 --profile
```

The harness creates an in-memory SQLite database containing deterministic supplied
observations for one object. Zones alternate every three observations, timestamps
advance by 100 ms, and the query selects confirmations in the final ten timestamps.
The database setup and output hashing are excluded from query timing and traced
peak memory. One warm-up query precedes repeated `perf_counter` measurements.
A separate query measures Python allocations with `tracemalloc`; optional
`cProfile` output uses another separate query and lists the top 15 cumulative
stages. Traced memory does not represent total process RSS or SQLite native memory.

JSON output records Python, SQLite and platform versions, workload and result
SHA-256 hashes, exact query settings, event count, every timing sample, their
median, and peak traced bytes. Counts are limited to 10–1,000,000 observations and
1–20 repeats. The upper limits can still take substantial CPU time and memory.

For a comparison, run the same command on each revision on the same idle machine
and compare workload configuration and both hashes before interpreting timings.
Keep measurements with the experiment record, rather than treating them as
portable performance guarantees or timing assertions. This narrow interval
workload stresses scanning prior evidence while retaining few results; a full
interval necessarily retains all returned events. It does not measure ingest,
HTTP latency, model quality, or video processing.

Zone-change derivation scans ordered observations without materializing a history
copy and retains only events whose confirmation timestamps satisfy the requested
inclusive bounds. It still processes evidence before the interval, preserving
debounce and reset semantics. The public `history` API continues to return full
observation records, including supplied tracklet IDs.
