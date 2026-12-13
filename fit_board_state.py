"""Fit BoardState features to exact full/single minimax values.

Each JSONL row contains exactly ``val``, ``par`` and ``V``. Run from the
WitchEngine root, for example:

    python fit_board_state.py
    python fit_board_state.py --ns 2 3 4
    python fit_board_state.py --force
"""
import argparse
import importlib.util
import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fit_minimax import solve as solve_full  # noqa: E402
from fit_single import exact_values as solve_single  # noqa: E402
from minimax_canonical import CanonicalSolver  # noqa: E402


# Load the actual BoardState class from the sibling The_Witchs_Game project.
BOARD_STATE_FILE = ROOT.parent / "The_Witchs_Game" / "modes" / "common.py"
_spec = importlib.util.spec_from_file_location(
    "the_witchs_game_common_for_fit", BOARD_STATE_FILE
)
if _spec is None or _spec.loader is None:
    raise RuntimeError(f"Cannot load BoardState source: {BOARD_STATE_FILE}")
_common = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_common)
BoardState = _common.BoardState


def board_from_info_state(n, alive, dets, edges):
    """Encode an information state using PlayerState's val/par conventions."""
    values = [0] * (2 * n + 1)
    partners = [0] * (2 * n + 1)
    next_position = 1

    def add_determined(value):
        nonlocal next_position
        values[next_position] = value
        partners[next_position] = next_position
        next_position += 1

    def add_pair(first_value, second_value):
        nonlocal next_position
        first, second = next_position, next_position + 1
        values[first], values[second] = first_value, second_value
        partners[first], partners[second] = second, first
        next_position += 2

    alive_set = set(alive)
    for value in dets:
        add_determined(value)

    degree = {value: 0 for value in range(1, n + 1)}
    for first_value, second_value in edges:
        add_pair(first_value, second_value)
        degree[first_value] += 1
        degree[second_value] += 1

    det_count = {value: 0 for value in range(1, n + 1)}
    for value in dets:
        det_count[value] += 1

    for value in range(1, n + 1):
        if value not in alive_set:
            for _ in range(2):
                values[next_position] = value
                partners[next_position] = -1
                next_position += 1
            continue
        unknown_count = 2 - det_count[value] - degree[value]
        if unknown_count < 0:
            raise ValueError(
                f"Illegal state n={n}: value {value} overused in "
                f"dets={dets}, edges={edges}"
            )
        next_position += unknown_count  # U positions stay val=0, par=0.

    if next_position != 2 * n + 1:
        raise ValueError(
            f"State has {next_position - 1} cards, expected {2 * n}: "
            f"n={n}, alive={alive}, dets={dets}, edges={edges}"
        )
    return make_board(n, values, partners)


def make_board(n, values, partners):
    # U cards use val=0; all represented values, including removed cards,
    # account for the other occurrences in the original deck.
    from collections import Counter
    known = Counter(values[1:])
    unused = [value for value in range(1, n + 1)
              for _ in range(2 - known[value])]
    return BoardState(n, values, partners, unused)


def feature_vector(board):
    return board.feature_vector()


def full_samples(ns):
    for n in ns:
        table = solve_full(n, "full")
        alive_states = 0
        for (alive, dets, edges), value in table.items():
            if not alive or not math.isfinite(value):
                continue
            board = board_from_info_state(n, alive, dets, edges)
            yield board.val, board.par, float(value), feature_vector(board)
            alive_states += 1
        print(f"full n={n}: {alive_states} finite states", flush=True)


def single_samples(ns):
    for n in ns:
        solver = CanonicalSolver(n, "single")
        alive = tuple(range(1, n + 1))
        emitted = set()
        for (state_alive, dets, edges) in solver.states:
            if not state_alive:
                continue
            value = solver.value((state_alive, dets, edges))
            board = board_from_info_state(n, state_alive, dets, edges)
            key = (tuple(board.val), tuple(board.par))
            if key in emitted:
                continue
            emitted.add(key)
            yield board.val, board.par, float(value), feature_vector(board)
        print(f"single n={n}: {len(emitted)} canonical states", flush=True)


def rounded_metrics(prediction, target, sample_weights=None):
    rounded = np.floor(prediction + 0.5)
    error = rounded - target
    if sample_weights is None:
        sample_weights = np.full(len(target), 1.0 / len(target))
    return {
        "rounded_mse": float(np.dot(sample_weights, error ** 2)),
        "rounded_mae": float(np.dot(sample_weights, np.abs(error))),
        "rounded_exact_rate": float(np.dot(sample_weights, error == 0)),
        "continuous_rmse": float(np.sqrt(np.dot(sample_weights, (prediction - target) ** 2))),
        "continuous_r2": float(1 - np.dot(sample_weights, (prediction - target) ** 2)
                               / np.dot(sample_weights, (target - np.dot(sample_weights, target)) ** 2)),
        "rounded_r2": float(1 - np.dot(sample_weights, error ** 2)
                            / np.dot(sample_weights, (target - np.dot(sample_weights, target)) ** 2)),
    }


def tune_rounded_mse(matrix, target, initial_weights, max_passes=150,
                     sample_weights=None):
    """Coordinate-search weighted MSE after rounding predictions to V."""
    if sample_weights is None:
        sample_weights = np.full(len(target), 1.0 / len(target))
    weights = np.asarray(initial_weights, dtype=float).copy()
    prediction = matrix @ weights
    rounded = np.floor(prediction + 0.5)
    best_loss = float(np.dot(sample_weights, (rounded - target) ** 2))
    steps = np.maximum(np.abs(weights) * 0.1, 0.02)
    passes = 0

    for passes in range(1, max_passes + 1):
        improved = False
        for column in range(matrix.shape[1]):
            best_column_loss = best_loss
            best_delta = 0.0
            best_prediction = prediction
            for delta in (-steps[column], steps[column]):
                candidate = prediction + delta * matrix[:, column]
                candidate_rounded = np.floor(candidate + 0.5)
                loss = float(np.dot(sample_weights, (candidate_rounded - target) ** 2))
                if loss < best_column_loss - 1e-12:
                    best_column_loss = loss
                    best_delta = delta
                    best_prediction = candidate
            if best_delta:
                weights[column] += best_delta
                prediction = best_prediction
                best_loss = best_column_loss
                improved = True
        if not improved:
            steps *= 0.5
            if float(np.max(steps)) < 1e-6:
                break

    return weights, passes


def fit_rows(mode, rows, targets, output_path=None):
    matrix = np.asarray(rows, dtype=float)
    target = np.asarray(targets, dtype=float)
    sample_weights = np.full(len(target), 1.0 / len(target))
    sqrt_weights = np.sqrt(sample_weights)
    least_squares_weights, *_ = np.linalg.lstsq(
        matrix * sqrt_weights[:, None], target * sqrt_weights, rcond=None
    )
    ls_prediction = matrix @ least_squares_weights
    tuned_weights, passes = tune_rounded_mse(
        matrix, target, least_squares_weights, sample_weights=sample_weights
    )
    tuned_prediction = matrix @ tuned_weights
    ls_metrics = rounded_metrics(ls_prediction, target, sample_weights)
    tuned_metrics = rounded_metrics(tuned_prediction, target, sample_weights)
    report = {
        "mode": mode,
        "samples": len(target),
        "weighting": "each input state equal",
        "rank": int(np.linalg.matrix_rank(matrix)),
        "least_squares": {
            "weights": [float(weight) for weight in least_squares_weights],
            **ls_metrics,
        },
        "rounded_tuned": {
            "objective": "mean_squared_error(floor(Xw+0.5), V); equal weight per input state",
            "weights": [float(weight) for weight in tuned_weights],
            "passes": passes,
            **tuned_metrics,
        },
    }
    print(
        f"{mode}: samples={len(target)} rank={report['rank']}/{matrix.shape[1]} "
        f"LS RMSE={report['least_squares']['continuous_rmse']:.4f} "
        f"rounded MSE={report['least_squares']['rounded_mse']:.4f} -> "
        f"{report['rounded_tuned']['rounded_mse']:.4f} "
        f"exact={report['rounded_tuned']['rounded_exact_rate']:.1%}"
    )
    print("  LS weights =", [round(float(w), 6) for w in least_squares_weights])
    print("  tuned weights =", [round(float(w), 6) for w in tuned_weights])
    if output_path is not None:
        print("  data =", output_path)
    return report


def fit_and_write(mode, samples, output_path, force):
    if output_path.exists() and not force:
        raise FileExistsError(
            f"Output exists: {output_path}; pass --force to replace it"
        )
    output_path.parent.mkdir(parents=True, exist_ok=True)

    rows, targets = [], []
    with output_path.open("w", encoding="utf-8", newline="\n") as stream:
        for values, partners, target, features in samples:
            stream.write(json.dumps(
                {"val": values, "par": partners, "V": target},
                separators=(",", ":"),
            ) + "\n")
            rows.append(features)
            targets.append(target)
    return fit_rows(mode, rows, targets, output_path)


def fit_existing(mode, input_path):
    return fit_existing_paths(mode, [input_path], input_path)


def fit_existing_paths(mode, input_paths, report_input):
    """Fit JSONL rows with equal weight per canonical/equivalence-class row."""
    rows, targets = [], []
    for input_path in input_paths:
        with input_path.open("r", encoding="utf-8") as stream:
            for line in stream:
                record = json.loads(line)
                n = (len(record["val"]) - 1) // 2
                board = make_board(n, record["val"], record["par"])
                rows.append(feature_vector(board))
                targets.append(float(record["V"]))
    return fit_rows(mode, rows, targets, report_input)


def main():
    parser = argparse.ArgumentParser(
        description="Fit shared BoardState feature vector to exact minimax V"
    )
    parser.add_argument("--ns", type=int, nargs="+", default=[2, 3, 4, 5, 6])
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data" / "minimax")
    parser.add_argument("--force", action="store_true",
                        help="replace existing datasets and fit report")
    parser.add_argument("--refit", action="store_true",
                        help="reuse JSONL datasets without running minimax")
    parser.add_argument("--canonical-dir", type=Path,
                        help="Fit existing canonical JSONL with equal weight per row")
    parser.add_argument("--mode", choices=("single", "full"), default="single",
                        help="Mode used with --canonical-dir")
    args = parser.parse_args()

    if args.canonical_dir is not None:
        paths = [args.canonical_dir / f"{args.mode}_n{n}.jsonl" for n in args.ns]
        for path in paths:
            if not path.is_file():
                parser.error(f"Missing canonical dataset: {path}")
        report_path = args.canonical_dir / f"{args.mode}_fit_report.json"
        if report_path.exists() and not args.force:
            parser.error(f"Output exists: {report_path}; use --force")
        report = fit_existing_paths(args.mode, paths, args.canonical_dir)
        report["features"] = ["constant", "R", "D", "P", "U", "caseDxDx",
                              "caseDxPxy", "casePxyDxDy", "caseDxPxyPy",
                              "casePxyPxy", "casePxyPxz"]
        report["weighting"] = "equal weight per canonical state; no n balancing"
        report["inputs"] = [str(path) for path in paths]
        report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print("report =", report_path)
        return

    args.output_dir.mkdir(parents=True, exist_ok=True)
    report_path = args.output_dir / "rounded_fit_report.json"
    if report_path.exists() and not args.force:
        raise FileExistsError(f"Output exists: {report_path}; pass --force")
    reports = {}
    for mode, samples_fn in (("full", full_samples), ("single", single_samples)):
        path = args.output_dir / f"{mode}.jsonl"
        if args.refit:
            reports[mode] = fit_existing(mode, path)
        else:
            reports[mode] = fit_and_write(
                mode, samples_fn(args.ns), path, args.force
            )

    report_path.write_text(
        json.dumps(reports, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print("report =", report_path)


if __name__ == "__main__":
    main()
