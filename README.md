# SpatialMind

Where was the blue bottle last seen? SpatialMind is a workbench video-memory project. Its first release stores timestamped observations and retrieves the latest sighting of an object with a video reference. Later milestones will derive those observations from video and test how well identity survives occlusions.

Try the one-command, standard-library-only [self-contained replay demo](docs/DEMO.md): `python -S -m spatialmind.demo`. It uses embedded authored synthetic observations and a temporary database.

## Run the first slice

From this directory, using Python 3.11 or newer, no dependencies or GPU required:

```sh
python -m spatialmind --db workbench.sqlite ingest examples/workbench.jsonl
python -m spatialmind --db workbench.sqlite last-seen bottle_01
python -m spatialmind --db workbench.sqlite history bottle_01 --video workbench_demo
python -m unittest discover -s tests -v
```

The ingest command creates or migrates the database schema. All other CLI
commands open an existing database read-only; a missing path or incompatible
schema exits 2 without creating or migrating it.

The JSONL fixture is synthetic: object IDs, labels, zones and timestamps are supplied as input. The result describes the last recorded observation, not a prediction of the object's current position. No camera, learned detector or re-identification model is wired in yet.

For assigning supplied normalized image points to named regions, see [zone configuration](docs/ZONES.md).

See [30-day roadmap](docs/ROADMAP.md), [observation contract](docs/OBSERVATIONS.md), and [security checklist](SECURITY.md).

For reproducible uncertainty cases, see [synthetic occlusion and look-alike scenarios](docs/SCENARIOS.md).

For the CPU-only validated observation replay boundary, see [adapter usage](docs/ADAPTER.md).

For explicit missing and reobserved signals, see [visibility transitions](docs/VISIBILITY.md).

Inspect conservative identity proposals with the [position-and-gap association baseline](docs/ASSOCIATION.md).

For freshness-bounded, image-space LEFT_OF intervals between supplied object positions, see [temporal spatial relations](docs/RELATIONS.md).

Derive freshness-bounded image-space relations with [temporal LEFT_OF intervals](docs/RELATIONS.md).

Use two exact English query patterns through [controlled-language queries](docs/QUERIES.md).

Validate a frozen session-split fixture with the [authored synthetic evaluation set](docs/EVALUATION_SET.md).
Serve controlled-language queries locally through the [read-only HTTP API](docs/API.md).

Measure the supplied synthetic zone-event workload with the [CPU profiling harness](docs/PROFILING.md).
Compare memory retrieval with a [latest-observation-timestamp frame proxy](docs/FRAME_BASELINE.md) on the same frozen authored cases.
Run exact event and query scoring with the [synthetic CPU benchmark](docs/BENCHMARK.md).
