"""Synthetic-only make sampling experiment; never imported by the worker."""

import argparse
import copy
import hashlib
import json
import math
from pathlib import Path

if __package__:
    from . import shots
else:
    import shots


RIM = (100, 100, 200, 120)
DENSE_DROP = (
    (0.0, 0.000, -0.30),
    (0.1, 0.100, 0.70),
    (0.2, 0.160, 1.37),
    (0.3, 0.230, 1.95),
    (0.4, 0.310, 2.54),
    (0.5, 0.392, 3.13),
    (0.6, 0.510, 4.37),
)
SPARSE_DROP = tuple(point for point in DENSE_DROP if point[0] not in (0.3, 0.4))


def attempt(points):
    return {
        't': points[0][0],
        'rim': list(RIM),
        'ball_score': 0.9,
        'rim_score': 0.9,
        'path': [(time, 150 + 100 * horizontal, 100 + 20 * vertical, *RIM)
                 for time, horizontal, vertical in points],
    }


def crossing_probe(shot, max_gap):
    """Insert a hypothetical crossing on a copy, retaining production vetoes.

    This is a deliberately limited research candidate, not observed evidence.
    Fixed rim geometry avoids assuming equivalence across camera/rim changes.
    """
    if type(max_gap) not in (int, float) or not math.isfinite(max_gap) or max_gap <= 0:
        raise ValueError('max_gap must be a finite positive number')
    candidate = copy.deepcopy(shot)
    path = candidate['path']
    inserted = []
    same_rim = bool(path) and all(tuple(point[3:]) == tuple(path[0][3:]) for point in path)
    if same_rim:
        for index in range(1, len(path)):
            before = shots.rim_units(path[index - 1])
            after = shots.rim_units(path[index])
            if not (0 < after[0] - before[0] <= max_gap
                    and 0.6 <= before[2] < shots.UNDER_NET <= after[2]):
                continue
            fraction = (shots.UNDER_NET - before[2]) / (after[2] - before[2])
            horizontal = before[1] + fraction * (after[1] - before[1])
            if abs(horizontal) > shots.NET_EXIT_X:
                continue
            time = before[0] + fraction * (after[0] - before[0])
            rim_left, rim_top, rim_right, rim_bottom = path[0][3:]
            point = (time, (rim_left + rim_right) / 2 + horizontal * (rim_right - rim_left),
                     rim_top + shots.UNDER_NET * max(1.0, rim_bottom - rim_top),
                     rim_left, rim_top, rim_right, rim_bottom)
            path.insert(index, point)
            inserted.append({'time': time, 'horizontal': horizontal,
                             'vertical': shots.UNDER_NET, 'source': 'hypothetical_linear_crossing'})
            break
    return shots.decide(candidate), inserted


def fixtures():
    def case(name, points, expected_make, note):
        return {'name': name, 'shot': attempt(points), 'expected_make': expected_make, 'note': note}

    cases = [
        case('dense_descending_make', DENSE_DROP, True, 'Synthetic intended basket.'),
        case('same_make_two_missing_samples', SPARSE_DROP, True, 'Same intended path; two detections omitted.'),
        case('sideways_excursion', ((0, 0, -0.3), (0.1, 0.9, 0.7), *SPARSE_DROP[2:]), False,
             'Observed sideways excursion must retain the production veto.'),
        case('upward_bounce', (*SPARSE_DROP, (0.7, 0.1, -0.4)), False,
             'Observed return above rim after exit.'),
        case('sideways_escape', (*SPARSE_DROP[:-1], (0.6, 1.1, 4.37)), False,
             'Observed lateral drift after the crossing.'),
        case('long_gap', (*SPARSE_DROP[:3], (1.4, 0.392, 3.13), (1.5, 0.51, 4.37)), False,
             'Intended synthetic miss during an unobserved gap. Existing terminal-disappearance '
             'fallback accepts it too; the observations do not establish the hidden outcome.'),
        case('upward_held_ball', ((0, 0, 1.4), (0.2, 0, 0.9), (0.3, 0, 0.5)), False,
             'Upward motion has no descending under-net bracket.'),
        case('off_center_crossing', ((0, 0, -0.3), (0.1, 0.2, 0.7), (0.2, 0.4, 1.37),
                                    (0.5, 0.7, 3.13), (0.6, 0.8, 4.37)), False,
             'The hypothetical crossing itself is too far sideways.'),
        case('ball_switch_indistinguishable_from_make', SPARSE_DROP, False,
             'Hidden synthetic identity switch: same observed coordinates, but exit is another ball. '
             'No coordinate-only rule can distinguish this from the sparse positive.'),
    ]
    changed_rim = case('changed_rim_geometry', SPARSE_DROP, False,
                       'Hypothetical interpolation across changed rim geometry must abstain.')
    changed_rim['shot']['path'] = [
        (time, horizontal + (400 if time >= 0.5 else 0), vertical,
         left + (400 if time >= 0.5 else 0), top, right + (400 if time >= 0.5 else 0), bottom)
        for time, horizontal, vertical, left, top, right, bottom in changed_rim['shot']['path']
    ]
    cases.append(changed_rim)
    return cases


def run_experiment(max_gap):
    rows = []
    for case in fixtures():
        baseline = shots.decide(copy.deepcopy(case['shot']))
        candidate, inserted = crossing_probe(case['shot'], max_gap)
        rows.append({'name': case['name'], 'expected_make': case['expected_make'],
                     'baseline_make': baseline['made'], 'candidate_make': candidate['made'],
                     'hypothetical_samples': inserted, 'note': case['note']})
    baseline_errors = sum(row['baseline_make'] != row['expected_make'] for row in rows)
    candidate_errors = sum(row['candidate_make'] != row['expected_make'] for row in rows)
    return {
        'status': 'synthetic_diagnostic_not_model_accuracy',
        'production_change': False,
        'promotion_ready': False,
        'max_gap_seconds': max_gap,
        'rule_source_sha256': hashlib.sha256(Path(shots.__file__).read_bytes()).hexdigest(),
        'baseline_errors': baseline_errors,
        'candidate_errors': candidate_errors,
        'cases': rows,
        'limitation': 'Expected values describe constructed scenarios, not hand-reviewed detections. '
                      'Synthetic controls are not a precision/recall dataset. Ball identity, source '
                      'coverage and real-film validation remain necessary; do not promote on counts.',
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--max-gap', required=True, type=float,
                        help='Explicit experimental crossing gap in seconds; no production default.')
    args = parser.parse_args()
    try:
        report = run_experiment(args.max_gap)
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
