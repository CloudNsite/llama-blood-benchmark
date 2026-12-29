"""Recalculate the published ratios from the two round tables. Run from the package root.
This checks arithmetic and consistency with the recorded decisions. It cannot audit the private streams.
"""
import csv
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median


def read_table(name):
    with Path('tables', name + '.csv').open(encoding='utf-8', newline='') as stream:
        return list(csv.DictReader(stream))


def check(actual, expected, where):
    if not math.isclose(float(actual), float(expected), rel_tol=1e-10, abs_tol=1e-10):
        raise ValueError(f'{where} differs, {actual} versus {expected}')


def score(study, condition, phase, against):
    item = scores[study]
    if study == 1:
        return item[condition]
    if study == 2:
        return item[condition]['blood_vs_' + against]
    return item['conditions'][condition]['phases'][phase]['compare'][against]


scores = {i: json.loads(Path(f'study{i}', 'score.json').read_text()) for i in range(1, 4)}
for rounds, comparisons, n_rows, n_pairs in [
    ('earlier-rounds', 'earlier', 738, 25),
    ('rounds', 'comparisons', 828, 48),
]:
    values = defaultdict(dict)
    rows = read_table(rounds)
    pairs = read_table(comparisons)
    if len(rows) != n_rows or len(pairs) != n_pairs:
        raise ValueError(f'Unexpected row count in {rounds} or {comparisons}')
    for r in rows:
        i = int(r.get('study', 3))
        condition = r['condition']
        phase = r.get('phase', 'counted')
        key = (i, condition, phase, r['arm'], int(r['block']))
        field = 'first_ms' if condition == '8b-D' else 'elapsed' if phase == 'first' else 'tok_s'
        if r['round'] in values[key]:
            raise ValueError(f'Duplicate round for {key}')
        values[key][r['round']] = float(r[field])
    seen = set()
    used = set()
    results = Counter()
    for pair in pairs:
        i = int(pair.get('study', 3))
        condition = pair['condition']
        phase = pair.get('phase', 'counted')
        opponent = pair['against']
        label = (i, condition, phase, opponent)
        if label in seen:
            raise ValueError(f'Duplicate comparison for {label}')
        seen.add(label)
        target = score(*label)
        ratios = []
        for block in range(6):
            speeds = []
            for arm in ('blood', opponent):
                key = (i, condition, phase, arm, block)
                used.add(key)
                expected = 3 if phase in ('later', 'counted') else 1
                if len(values[key]) != expected:
                    raise ValueError(f'Unexpected round count for {key}')
                speeds.append(median(values[key].values()))
            blood, other = speeds
            v = other / blood if phase == 'first' or condition == '8b-D' else blood / other
            check(v, pair[f'b{block}'], label)
            check(v, target['ratios'][block], label)
            ratios.append(v)
        check(median(ratios), pair['median'], label)
        check(median(ratios), target['median_ratio' if i == 1 else 'median'], label)
        if i == 3:
            for day in (0, 1):
                daily = median(ratios[day * 3:day * 3 + 3])
                check(daily, pair[f'day{day + 1}'], label)
                check(daily, target['days'][day], label)
        if pair['verdict'] != target['verdict']:
            raise ValueError(f'Verdict differs for {label}')
        if i == 3 and scores[i]['conditions'][condition]['void']:
            decision = 'no claim: a reply was rejected'
        elif min(ratios) > 1:
            decision = 'llama.blood faster'
        elif max(ratios) < 1:
            decision = 'llama.cpp faster'
        else:
            decision = 'no clear difference'
        if condition == '8b-D':
            decision += ' to first text'
        if decision != target['verdict']:
            raise ValueError(f'Unexpected decision for {label}')
        results[decision] += 1
    if used != set(values):
        raise ValueError(f'Unused rows in {rounds}')
    print(f'{len(rows)} rounds and {len(seen)} comparisons checked in {comparisons}.csv')
    for name, number in sorted(results.items()):
        print(f'  {number} {name}')
