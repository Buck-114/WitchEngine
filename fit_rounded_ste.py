"""Compare full-batch STE gradient descent with rounded coordinate fitting."""
import json
from pathlib import Path

import numpy as np
from fit_board_state import BoardState, feature_vector, rounded_metrics


def descend(x, y, counts, initial, learning_rate, steps=2000):
    # Grouped rows preserve the exact sample-weighted full-batch objective.
    scale = np.maximum(np.sqrt(np.average(x * x, axis=0, weights=counts)), 1.0)
    z = x / scale
    beta = np.asarray(initial) * scale
    probabilities = counts / counts.sum()
    best = beta.copy()
    best_loss = float(np.dot(probabilities, (np.floor(z @ beta + 0.5) - y) ** 2))
    initial_loss = best_loss
    best_step = 0
    for step in range(1, steps + 1):
        error = np.floor(z @ beta + 0.5) - y
        # STE: use derivative 1 for rounding; this is a surrogate gradient.
        gradient = 2 * z.T @ (probabilities * error)
        beta -= learning_rate * gradient
        loss = float(np.dot(probabilities, (np.floor(z @ beta + 0.5) - y) ** 2))
        if loss < best_loss:
            best_loss, best, best_step = loss, beta.copy(), step
    return best / scale, {
        'learning_rate': learning_rate, 'steps': steps,
        'best_step': best_step, 'initial_mse': initial_loss,
        'best_mse': best_loss, 'final_mse': loss,
    }


def main():
    root = Path(__file__).resolve().parent / 'data' / 'minimax'
    previous = json.loads((root / 'rounded_fit_report.json').read_text(encoding='utf-8'))
    reports = {}
    for mode in ('full', 'single'):
        rows, targets = [], []
        with (root / (mode + '.jsonl')).open(encoding='utf-8') as stream:
            for line in stream:
                row = json.loads(line)
                board = BoardState((len(row['val']) - 1) // 2, row['val'], row['par'])
                rows.append(feature_vector(board))
                targets.append(row['V'])
        x, y = np.asarray(rows), np.asarray(targets)
        grouped, counts = np.unique(np.column_stack((x, y)), axis=0, return_counts=True)
        trials = []
        for start in ('least_squares', 'rounded_tuned'):
            for rate in (0.001, 0.01, 0.05, 0.1):
                weights, trial = descend(grouped[:, :-1], grouped[:, -1], counts,
                                         previous[mode][start]['weights'], rate)
                trial.update(start=start, weights=weights.tolist())
                trials.append(trial)
        winner = min(trials, key=lambda trial: trial['best_mse'])
        reports[mode] = {
            'samples': len(y), 'unique_feature_target_rows': len(counts),
            'rounding': 'floor(Xw + 0.5)', 'optimizer': 'full-batch STE gradient descent',
            'evaluation': 'training set; not held-out',
            'baseline': previous[mode], 'trials': trials,
            'best': {**winner, **rounded_metrics(x @ winner['weights'], y)},
        }
        print(mode, json.dumps(reports[mode]['best']), flush=True)
    output = root / 'ste_fit_report.json'
    output.write_text(json.dumps(reports, indent=2) + '\n', encoding='utf-8')
    print(output)


if __name__ == '__main__':
    main()
