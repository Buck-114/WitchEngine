"""Export canonical minimax states as neural-network feature matrices.

Run from the WitchEngine root:
    python export_nn_vectors.py
    python export_nn_vectors.py --ns 2 3 4 5 6 7 8
"""
import argparse
import json
from pathlib import Path

import numpy as np

from fit_board_state import BoardState, make_board, feature_vector

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data" / "minimax" / "canonical"
OUTPUT_DIR = ROOT / "data" / "nn"
FEATURE_NAMES = (
    "R",
    "D",
    "P",
    "U",
    "caseDxDx",
    "caseDxPxy",
    "casePxyPxy",
    "casePxyPxz",
)


def export_mode(mode, ns, output_dir):
    features, targets, sizes = [], [], []
    for n in ns:
        path = DATA_DIR / f"{mode}_n{n}.jsonl"
        if not path.is_file():
            raise FileNotFoundError(f"Missing input data: {path}")
        with path.open("r", encoding="utf-8") as stream:
            for line_number, line in enumerate(stream, 1):
                record = json.loads(line)
                if set(record) != {"val", "par", "V"}:
                    raise ValueError(f"Unexpected fields in {path}:{line_number}")
                board_size = (len(record["val"]) - 1) // 2
                if board_size != n:
                    raise ValueError(f"n mismatch in {path}:{line_number}")
                board = make_board(n, record["val"], record["par"])
                # Drop the constant intercept used by linear regression.
                features.append(feature_vector(board)[1:])
                targets.append(float(record["V"]))
                sizes.append(n)

    X = np.asarray(features, dtype=np.float32)
    y = np.asarray(targets, dtype=np.float32)
    n_values = np.asarray(sizes, dtype=np.int8)
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{mode}_n{min(ns)}-{max(ns)}.npz"
    np.savez_compressed(
        output_path,
        X=X,
        y=y,
        n=n_values,
        feature_names=np.asarray(FEATURE_NAMES),
        mode=np.asarray(mode),
    )
    print(f"{mode}: X={X.shape}, y={y.shape}, n={n_values.shape}")
    print(f"  per n: " + ", ".join(
        f"{n}={int(np.count_nonzero(n_values == n))}" for n in ns
    ))
    print(f"  output: {output_path}")
    return output_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ns", type=int, nargs="+", default=list(range(2, 9)))
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    args = parser.parse_args()
    if any(n < 2 for n in args.ns):
        parser.error("n must be >= 2")
    ns = sorted(set(args.ns))
    for mode in ("single", "full"):
        export_mode(mode, ns, args.output_dir)


if __name__ == "__main__":
    main()
