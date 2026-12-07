"""Compare memory retrieval with a latest-observation-timestamp frame proxy."""
import argparse
from contextlib import closing
import hashlib
import io
import json
import math
from pathlib import Path
import re
import sqlite3
import sys

from .eval_set import MAX_BYTES, validate_manifest
from .queries import answer, compile_request
from .store import _unique_keys, connect, ingest


def latest_frame_answer(observations, prompt, video):
    """Use only rows at this video's global maximum observation timestamp."""
    compiled = compile_request(prompt, video)
    if compiled is None:
        return {'status': 'unsupported', 'reason': 'unsupported_pattern'}
    if compiled['operation'] == 'zone_changes':
        return {'status': 'unsupported', 'reason': 'temporal_history_unavailable'}
    rows = [row for row in observations if row['video'] == video]
    latest = max((row['t_ms'] for row in rows), default=None)
    evidence = next((dict(row) for row in rows
                     if row['t_ms'] == latest
                     and row['object_id'] == compiled['parameters']['object_id']), None)
    return {'status': 'answered' if evidence is not None else 'evidence_missing',
            'query': compiled, 'evidence': evidence}


def _canonical(value):
    # JSON serialization distinguishes booleans from integers, unlike Python ==.
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(',', ':'))


def compare_cases(cases, memory_predictions, frame_predictions):
    """Score aligned prediction lists by exact status and canonical JSON evidence."""
    if len(cases) != len(memory_predictions) or len(cases) != len(frame_predictions):
        raise ValueError('cases and predictions must have equal lengths')
    statuses = ('answered', 'evidence_missing', 'unsupported')
    totals = {arm: {'correct': 0, 'total': len(cases),
                    'by_expected_status': {status: {'correct': 0, 'total': 0}
                                           for status in statuses}}
              for arm in ('memory', 'frame')}
    outcomes = dict(memory_win=0, frame_win=0, both_correct=0, both_wrong=0)
    results = []
    for case, memory, frame in zip(cases, memory_predictions, frame_predictions):
        expected = {'status': case['expected_status'], 'evidence': case['expected_evidence']}
        correct = []
        for arm, prediction in (('memory', memory), ('frame', frame)):
            actual = {'status': prediction.get('status'), 'evidence': prediction.get('evidence')}
            match = _canonical(actual) == _canonical(expected)
            correct.append(match)
            totals[arm]['correct'] += int(match)
            bucket = totals[arm]['by_expected_status'][case['expected_status']]
            bucket['total'] += 1
            bucket['correct'] += int(match)
        outcome = ('both_correct' if all(correct) else 'memory_win' if correct[0]
                   else 'frame_win' if correct[1] else 'both_wrong')
        outcomes[outcome] += 1
        results.append({'case_id': case['case_id'], 'prompt': case['prompt'],
                        'expected': expected, 'memory': memory, 'frame': frame,
                        'memory_correct': correct[0], 'frame_correct': correct[1],
                        'outcome': outcome})
    return {'memory': totals['memory'], 'frame': totals['frame'],
            'outcomes': outcomes, 'cases': results}


def _load(path, expected_sha256):
    if expected_sha256 is not None and (
            not isinstance(expected_sha256, str)
            or re.fullmatch(r'[0-9a-fA-F]{64}', expected_sha256) is None):
        raise ValueError('expected_sha256 must be a 64-character hexadecimal digest')
    with Path(path).open('rb') as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError('manifest exceeds 1 MiB limit')
    digest = hashlib.sha256(raw).hexdigest()
    if expected_sha256 is not None and digest != expected_sha256.lower():
        raise ValueError('manifest SHA256 mismatch')
    def reject_constant(value):
        raise ValueError('nonfinite JSON number: ' + value)
    def finite_float(value):
        number = float(value)
        if not math.isfinite(number):
            raise ValueError('nonfinite JSON number')
        return number
    manifest = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_keys,
                          parse_constant=reject_constant, parse_float=finite_float)
    validate_manifest(manifest)
    return manifest, digest


def run_comparison(path, split='all', expected_sha256=None):
    """Run both arms on the same selected authored cases without persistent writes."""
    if split not in ('all', 'dev', 'test'):
        raise ValueError('split must be all, dev or test')
    manifest, digest = _load(path, expected_sha256)
    groups = {name: ([], [], []) for name in ('dev', 'test') if split in ('all', name)}
    session_metadata = []
    for session in manifest['sessions']:
        if session['split'] not in groups:
            continue
        cases, memory, frame = groups[session['split']]
        observations = session['observations']
        with closing(connect(':memory:')) as db:
            raw = ''.join(json.dumps(row, allow_nan=False) + '\n' for row in observations)
            ingest(db, io.BytesIO(raw.encode('utf-8')))
            for case in session['query_cases']:
                cases.append(case)
                memory.append(answer(db, case['prompt'], session['video']))
                frame.append(latest_frame_answer(observations, case['prompt'], session['video']))
        session_metadata.append({'session_id': session['session_id'], 'split': session['split'],
                                 'video': session['video'],
                                 'latest_observation_timestamp': max(row['t_ms'] for row in observations)})
    combined = tuple([item for group in groups.values() for item in group[index]]
                     for index in range(3))
    return {'sha256': digest, 'version': manifest['version'],
            'provenance': manifest['provenance'], 'split': split,
            'baseline': {'kind': 'latest_observation_timestamp', 'actual_image_frames': False,
                         'temporal_policy': 'abstain'},
            'sessions': session_metadata,
            'splits': {name: compare_cases(*group) for name, group in groups.items()},
            'overall': compare_cases(*combined)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('--split', choices=('all', 'dev', 'test'), default='all')
    parser.add_argument('--expected-sha256')
    args = parser.parse_args(argv)
    try:
        result = run_comparison(args.manifest, args.split, args.expected_sha256)
    except (OSError, ValueError, RecursionError, OverflowError, TypeError, sqlite3.Error) as exc:
        print(f'error: {exc}', file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, allow_nan=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
