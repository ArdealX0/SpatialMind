# Self-contained replay demo

From the source root with Python 3.11 or newer:

```sh
python -S -m spatialmind.demo
```

For a clean environment without installed packages or pip:

```sh
python3 -m venv --without-pip /tmp/spatialmind-demo-venv
/tmp/spatialmind-demo-venv/bin/python -S -m spatialmind.demo
```

Run from the checked-out source root; no package installation is needed. The command uses only the Python standard library, needs no GPU, and downloads no data or weights. It accepts no configuration or output paths. It prints one deterministic JSON document after all checks pass, or exits with status 2 and a diagnostic on stderr without a success document. Local IPv4 loopback sockets must be available.

The embedded source consists of five authored synthetic observations, not a video clip or detector output. Three observations place `bottle_01` at a desk at 1000 ms and a shelf at 2000 and 3000 ms in `demo_recording`. Its supplied tracklet changes from `track_before` to `track_after`. A mug has an unknown zone; another recording contains the same bottle ID at 9000 ms as a recording-scope distractor. No media, camera, model, learned identity assignment, or visual accuracy claim is involved.

The demo writes temporary JSONL, validates it through `ReplayAdapter.observations()`, serializes those observations into SQLite ingestion, and repeats ingestion to check exact idempotency counters. It closes the writer and reopens SQLite read-only to verify persistence. It returns the source observations and SHA-256 of their canonical JSONL alongside actual query evidence: recording-scoped last seen, history across supplied tracklets, a zone-change event confirmed at 3000 ms within an inclusive interval, snapshots at 1500 and 3000 ms, missing evidence, and unsupported wording.

It also starts the existing read-only API on `127.0.0.1` with an operating-system-assigned port, sends a real HTTP `POST /query`, and checks the returned JSON against the expected last-seen answer. No external network is used. The server, client, thread, connections, source file and database are cleaned up on completion or failure. Temporary paths and assigned ports are excluded from output. Python callers can use `spatialmind.demo.run_demo()` to obtain the verified dictionary.

This stage demonstrates the existing observation replay, storage, retrieval and local API boundaries. Zones, object IDs and tracklets are authored inputs. Snapshots mean last observed evidence and may contain stale or unknown locations. The confirmed zone difference is derived from supplied observations; it does not prove physical movement or infer what happened between them. The demo does not depend on pending perception integrations or provide a video-to-memory pipeline.
