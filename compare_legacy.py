"""Compare legacy evaluators with nine-feature models on identical records."""
import argparse
import json
from pathlib import Path
import numpy as np
from fit_board_state import BoardState, feature_vector, rounded_metrics
from modes.classic.agent.greedy.witch.heuristic import features, WEIGHTS_FULL
from modes.classic.agent.greedy.witch.single import features_single, WEIGHTS_SINGLE
from modes.classic.judge.info_state import unknown_values


def information_state(values, par):
    n = (len(values) - 1) // 2
    removed = {values[i] for i in range(1, len(values)) if par[i] == -1}
    alive = tuple(v for v in range(1, n + 1) if v not in removed)
    dets = tuple(sorted(values[i] for i in range(1, len(values)) if par[i] == i))
    edges = tuple(sorted(tuple(sorted((values[i], values[par[i]])))
                         for i in range(1, len(values)) if par[i] > i))
    assert sum(unknown_values(alive, dets, edges).values()) == sum(p == 0 for p in par[1:])
    return alive, dets, edges


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--canonical-dir', type=Path)
    args = parser.parse_args()
    root = args.canonical_dir or Path(__file__).resolve().parent / 'data' / 'minimax'
    if args.canonical_dir:
        single_report = json.loads((root / 'single_fit_report.json').read_text(encoding='utf-8'))
        report = {'single': single_report}
    else:
        report = json.loads((root / 'rounded_fit_report.json').read_text(encoding='utf-8'))
    result = {}
    for mode in (('single',) if args.canonical_dir else ('full', 'single')):
        old_fn, old_w = (features, WEIGHTS_FULL) if mode == 'full' else (features_single, WEIGHTS_SINGLE)
        rows, old, targets = [], [], []
        paths = ([root / Path(path).name for path in report[mode]['inputs']]
                 if args.canonical_dir else [root / (mode + '.jsonl')])
        for path in paths:
            with path.open(encoding='utf-8') as stream:
                for line in stream:
                    record = json.loads(line)
                    val, par = record['val'], record['par']
                    state = information_state(val, par)
                    old.append(np.dot(old_fn(state), old_w))
                    rows.append(feature_vector(BoardState((len(val)-1)//2, val, par)))
                    targets.append(record['V'])
        x, y = np.asarray(rows), np.asarray(targets)
        predictions = {'legacy': np.asarray(old)}
        for model in ('least_squares', 'rounded_tuned'):
            predictions[model] = x @ report[mode][model]['weights']
        results = {}
        for model, pred in predictions.items():
            results[model] = {
                **rounded_metrics(pred, y),
                'continuous_r2': float(1 - np.sum((pred-y)**2) / np.sum((y-y.mean())**2)),
                'rounded_r2': float(1 - np.sum((np.floor(pred+0.5)-y)**2) / np.sum((y-y.mean())**2)),
            }
        result[mode] = {'samples':len(y), 'metrics':results}
        print(mode, json.dumps(result[mode]), flush=True)
    (root / 'legacy_comparison.json').write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    main()
