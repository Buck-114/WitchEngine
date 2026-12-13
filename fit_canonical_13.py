"""Refit the legacy 13-feature single model on current canonical records."""
import json
from pathlib import Path
import numpy as np
from compare_legacy import information_state
from fit_board_state import rounded_metrics, tune_rounded_mse
from modes.classic.agent.greedy.witch.single import features_single, WEIGHTS_SINGLE


def main():
    root = Path(__file__).resolve().parent / 'data' / 'minimax' / 'canonical'
    reference = json.loads((root / 'single_fit_report.json').read_text(encoding='utf-8'))
    rows, targets = [], []
    for name in reference['inputs']:
        with (root / Path(name).name).open(encoding='utf-8') as stream:
            for line in stream:
                record = json.loads(line)
                rows.append(features_single(information_state(record['val'], record['par'])))
                targets.append(record['V'])
    x, y = np.asarray(rows, dtype=float), np.asarray(targets, dtype=float)
    ls, *_ = np.linalg.lstsq(x, y, rcond=None)
    tuned, passes = tune_rounded_mse(x, y, ls)
    result = {'samples': len(y), 'weighting': 'equal per canonical state',
              'rank': int(np.linalg.matrix_rank(x)), 'models': {}}
    for name, weights in [('legacy_13', WEIGHTS_SINGLE), ('least_squares_13', ls), ('rounded_tuned_13', tuned)]:
        result['models'][name] = {'weights': list(weights), **rounded_metrics(x @ weights, y)}
    result['models']['rounded_tuned_13']['passes'] = passes
    for name in ('least_squares', 'rounded_tuned'):
        result['models'][name + '_9'] = reference[name]
    output = root / 'comparison_13_vs_9.json'
    output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, indent=2), flush=True)
    print('report =', output)


if __name__ == '__main__':
    main()
