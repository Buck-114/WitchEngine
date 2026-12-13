# Relational Imitation Experiment v1

## Protocol

- Python 3.13.15, NumPy 2.5.3; CPU-only NumPy training.
- Collection seeds: 1000 through 1063, each with n=8 and n=12. All 128 games terminated normally.
- Seed-group split: 48 training seeds / 16 validation seeds. Samples: 3364 training / 1250 validation.
- Same demonstrations, labels, masks and split for both trained models. Twenty epochs, batch size 128, model seed 7.
- Relational model: 13 public features per action, shared tanh hidden layer of size 16, 241 parameters, learning rate 0.01.
- Snapshot linear baseline: 63888 parameters, learning rate 0.08. This is a practical baseline comparison, not an architecture-only ablation.
- Evaluation seeds: 50000 through 50019, two swapped-seat games per seed for every condition. n=22 was absent from collection.
- Three models x two opponents x three board sizes x forty games = 720 model games. Teacher-vs-random reference adds 120 games, for 840 total.
- Checkpoints were saved before evaluation and reloaded from disk. No evaluation-driven tuning was performed.

## Held-Out Imitation

| Model | Exact teacher-label accuracy | Cross entropy |
| --- | ---: | ---: |
| Untrained relational | 28.00% | 2.696745 |
| Trained linear | 12.00% | 2.670831 |
| Trained relational | 50.08% | 1.769582 |

Teacher ties are randomized. Exact label accuracy is not the same as choosing a strategically equivalent action. These are supervised fit metrics, not win strength.

## Independent Games

Each cell is wins / 40 games; truncations remain in the denominator.

| n | Opponent | Untrained relational | Trained linear | Trained relational |
| ---: | --- | ---: | ---: | ---: |
| 8 | Random | 36 / 40 | 11 / 40 | 31 / 40 |
| 12 | Random | 36 / 40 | 9 / 40 | 39 / 40 |
| 22 | Random | 39 / 40 | 3 / 40 | 38 / 40 |
| 8 | Heuristic teacher | 7 / 40 | 1 / 40 | 0 / 40 |
| 12 | Heuristic teacher | 7 / 40 | 1 / 40 | 2 / 40 |
| 22 | Heuristic teacher | 6 / 40 | 0 / 40 | 1 / 40 |

The linear model truncated once at n=12 and nineteen times at n=22 against random. All other conditions completed. A truncation is not recorded as a fabricated loss or winner.

Teacher-vs-random reference wins: 36/40, 40/40 and 40/40 for n=8,12,22 respectively.

The report contains per-game records and 2000-resample board-pair bootstrap intervals. Against the teacher, trained-minus-untrained relational win-fraction differences were -0.175, -0.125 and -0.125. Their exploratory 95% intervals were [-0.275,-0.075], [-0.225,-0.049375] and [-0.25,0.0]. These are small-sample, single-training-seed results without multiple-comparison correction.

## Post-Run Validation Diagnosis

This read-only analysis used saved validation features and checkpoints, without changing weights. It uses deterministic argmax, matching the supervised metric convention; policy play instead randomizes exact score ties.

- First-flip states with a known pair: 334 validation samples. A predicted action was in any publicly remembered pair in 34.13% of samples before training and 94.61% after training.
- Second-flip states with a remembered match to the first card: 450 samples. The model selected a remembered match in 60.44% before training and 100.00% after training.
- Groups use FEATURE_NAMES entries `first_phase`, `known_mate_count` and `memory_matches_first`, intersected with the legal action mask. Predictions are from the stored MLP, not the teacher.

Thus supervised improvement includes relevant matching decisions, but does not establish better closed-loop play. The current data does not identify the causal reason for worse teacher matchups. In particular, teacher-state validation cannot establish robustness on states reached by the learned policy or after stale-memory errors.

## Conclusion

The relational representation transfers far better than the snapshot linear baseline against random opponents, including n=22. However, the untrained relational checkpoint was already strong against random, and training did not consistently improve on it. Training improved held-out imitation while reducing wins against the heuristic teacher in all three tested sizes. Do not promote this checkpoint to the game AI or present it as a strength improvement.

The next experiment should diagnose teacher disagreements on learned-policy trajectories and evaluate teacher-corrected data aggregation, using a new final evaluation seed range. The current evaluation range is now observed and must not be reused as an untouched test set after tuning.

## Artifacts and Reproduction

- [Full report](report.json)
- [Demonstrations](demonstrations.npz)
- [Untrained relational checkpoint](relational_initial.npz)
- [Trained relational checkpoint](relational.npz)
- [Trained linear checkpoint](linear.npz)

From the project root, use a new output directory:

```powershell
.\.venv-training\Scripts\python.exe -B -m modes.tarot_race.benchmark --output-dir artifacts/race_relational_v1_repeat --episodes 64 --epochs 20 --pairs 20 --seed 1000 --eval-seed 50000 --model-seed 7 --train-ns 8 12 --eval-ns 8 12 22
```

This reruns the recorded experiment, not a new untouched evaluation. Training and race integration regression: 82 tests passed. Independent finite differences checked all 61 parameters of a hidden-size-4 model, with maximum absolute gradient error approximately 3.03e-10. After final code formatting, retraining from the saved demonstrations reproduced every relational parameter exactly; the validation metric also matched exactly. Replaying the first swapped-seat pair in all 18 model/opponent/board-size conditions reproduced all 36 game records exactly.
