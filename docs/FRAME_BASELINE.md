# Memory versus latest-frame proxy

```sh
python -m spatialmind.frame_baseline examples/evaluation_set.json --split all \
  --expected-sha256 27860bc7c4b37702c6f9169a441ec5187e17855f1db3dbab5737c13a928a2403
```

This bounded, CPU-only comparison executes the same authored query cases through two arms. Memory runs the existing `queries.answer` against all supplied observations in a fresh in-memory database for each session. The frame arm sees only observations at the session's global maximum observation timestamp. It does not select a separate latest timestamp for each object. An object absent from that frame yields `evidence_missing`, even if an earlier observation exists. Video identifiers isolate sessions and never open media.

This is a **latest-observation-timestamp proxy**, not an image-frame model: no images, detector, learned model or actual frame timestamps are available. Metadata explicitly records `kind: latest_observation_timestamp`, `actual_image_frames: false`, and each session's selected timestamp. All zone-change requests abstain with `unsupported` and reason `temporal_history_unavailable`, including requests whose authored answer is an empty event list. Unsupported wording yields `unsupported_pattern` in both arms. Baseline answers use observations and the controlled-language compiler, never authored expected answers.

The command prints one JSON result. `splits` contains the selected `dev` and/or `test` summaries; `overall` combines their cases. Each summary reports `memory` and `frame` correct/total counts, denominators and correct counts by expected status, and all four outcome counts: `memory_win`, `frame_win`, `both_correct`, `both_wrong`. Memory wins and frame wins are paired wins/losses; the two remaining outcomes distinguish correct ties from wrong ties. Each case retains its prompt, authored expected status/evidence, observed outputs (including abstention reasons), correctness flags and outcome for diagnosis. Scoring requires exact status plus canonical JSON evidence; object key order is ignored, array order is preserved, and booleans and integers differ. Query and reason metadata do not affect scoring. Missing evidence is treated as null for non-answer outputs.

`--split` accepts `all` (default), `dev`, or `test`. Optional `--expected-sha256` pins the exact input bytes (64 hexadecimal characters; case insensitive). The file is read once, capped at 1 MiB, strictly decoded as UTF-8 JSON with duplicate keys and nonfinite/overflowing floats rejected, and checked by the existing manifest validator. Hashing and parsing use those same bytes. Invalid input exits 2 with stderr and no partial stdout. The command performs no network access or persistent file writes and accepts no external predictions.

Preserve the [frozen synthetic corpus](EVALUATION_SET.md) unchanged. These authored cases demonstrate retrieval contracts and the information limits of this proxy; they do not establish production accuracy, model performance, generalization or latency. Evaluate new real-world data separately rather than tuning the held-out authored labels.

Python callers can use `latest_frame_answer(observations, prompt, video)`, `compare_cases(cases, memory_predictions, frame_predictions)` with equally sized aligned lists, or `run_comparison(path, split='all', expected_sha256=None)`.
