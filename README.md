# SpatialMind

**Where was the blue bottle last seen, and when did it move?**

SpatialMind is an object-centric memory for video. It stores timestamped
observations of objects (which recording, when, where, and which tracklet saw
them) and answers questions about them with a pointer back to the exact
recording and time as evidence.

> **Current status:** the memory, query and evaluation layers work end to end
> on synthetic, hand-authored observations. No camera, learned detector or
> re-identification model is connected yet, so every result describes the
> last *recorded* observation, not a prediction of where an object is now.

## Quick start

Requires Python 3.11 or newer. There are no dependencies and no GPU is needed.

```sh
git clone https://github.com/ArdealX0/SpatialMind.git
cd SpatialMind

# One-command demo using a temporary database
python -S -m spatialmind.demo

# Or step through it yourself
python -m spatialmind --db workbench.sqlite ingest examples/workbench.jsonl
python -m spatialmind --db workbench.sqlite last-seen bottle_01
python -m spatialmind --db workbench.sqlite history bottle_01 --video workbench_demo
```

`last-seen` prints the latest observation as JSON:

```json
{"label": "blue bottle", "object_id": "bottle_01", "t_ms": 4200, "video": "workbench_demo", "zone": "desk-right"}
```

Optionally install it as a package (adds a `spatialmind` command):

```sh
pip install -e .            # core, standard library only
pip install -e ".[video]"   # adds OpenCV for the optional video reader
```

## Commands

| Command | What it does |
|---|---|
| `ingest FILE` | Atomically imports JSONL observations. Creates or migrates the schema. |
| `last-seen OBJECT` | Latest observation of an object, with its recording and timestamp. |
| `history OBJECT` | All observations of an object in timestamp order, across tracklets. |
| `zone-changes OBJECT` | Confirmed, debounced zone changes, optionally within a time window. |
| `snapshot --video V --at-ms T` | Last-observed state of every object at a point in a recording. |

Every command except `ingest` opens the database **read-only**. A missing file
or an incompatible schema exits with code 2 and leaves the file untouched.

## Features

- **Recording-scoped memory.** Object IDs and timestamps are never compared
  across recordings by accident. Re-importing the same file is idempotent.
- **Zones and events.** Map normalized image points to named rectangular
  zones, then derive zone changes that need repeated confirmation, so noisy
  boundaries don't create false moves and long gaps stay uncertain.
- **Identity handling.** Tracklet IDs are kept separate from session object
  IDs. Explicit *missing* and *reobserved* states mean an occlusion is never
  reported as a move, and a position-and-gap baseline proposes
  re-associations you can inspect.
- **Spatial relations.** Image-space `LEFT_OF` intervals that close as soon as
  either observation goes stale.
- **Queries.** Two exact English patterns ("Where was X last seen?" and zone
  changes) compile to validated operations. Anything else abstains.
- **Local API and evidence viewer.** A loopback-only, read-only HTTP endpoint,
  plus an HTML viewer that opens registered local media at the cited time.
- **Evaluation.** A frozen evaluation set split by session, an exact-match
  benchmark for events and queries, a comparison against a latest-frame
  baseline, and a CPU profiling harness.

## Project layout

```
spatialmind/   core package (store, CLI, zones, queries, API, evaluation)
tests/         unittest suite
examples/      synthetic JSONL and JSON fixtures
docs/          design notes and per-feature guides
```

## Documentation

| Topic | Guide |
|---|---|
| Getting started | [Demo](docs/DEMO.md) · [Observation contract](docs/OBSERVATIONS.md) · [Roadmap](docs/ROADMAP.md) |
| Spatial reasoning | [Zones](docs/ZONES.md) · [Track-to-zone](docs/TRACK_ZONES.md) · [Relations](docs/RELATIONS.md) · [Snapshots](docs/SNAPSHOTS.md) |
| Identity | [Visibility](docs/VISIBILITY.md) · [Association](docs/ASSOCIATION.md) · [Paired evaluation](docs/PAIRED_EVALUATION.md) · [Scenarios](docs/SCENARIOS.md) |
| Perception boundary | [Replay adapter](docs/ADAPTER.md) · [Video reader](docs/VIDEO.md) · [Runtime capabilities](docs/CAPABILITIES.md) |
| Querying | [Controlled-language queries](docs/QUERIES.md) · [HTTP API](docs/API.md) · [Evidence viewer](docs/EVIDENCE.md) |
| Evaluation | [Evaluation set](docs/EVALUATION_SET.md) · [Benchmark](docs/BENCHMARK.md) · [Frame baseline](docs/FRAME_BASELINE.md) · [Profiling](docs/PROFILING.md) |

## Running the tests

```sh
python -m unittest discover -s tests -v
```

The same command runs in GitHub Actions on every push and pull request.

## Limitations and next steps

- All observations are synthetic. Connecting a real segmenter or tracker
  through the [adapter](docs/ADAPTER.md) is the next milestone.
- Positions are in image space only. There is no depth, metric position or
  cross-camera identity yet.
- No real-time performance claims are made.

See [SECURITY.md](SECURITY.md) for data-handling and privacy guidelines.
