# Dual-array continuation experiment: frozen plan

This plan is written before collecting new data or observing final evaluation results.

## Scope

Continue from artifacts/race_dual_array_v1/relational.npz without changing teacher, encoder, architecture, game rules, or the default game AI. Keep all existing artifacts unchanged. This is supervised behavior-cloning continuation, not PPO or DAgger.

## Data and Training

- New collection seeds: 3000..3511, 512 seeds each at n=8 and n=12, total 1024 teacher self-play games.
- Split complete seed groups 75/25 using the existing deterministic collector. No snapshot features required.
- Encoder and teacher: dual-array-v1, 13 candidate features, hidden dimension 16 (241 parameters).
- Warm start from the existing trained checkpoint (original training had 128 demonstration games and 20 epochs).
- At most 100 additional epochs, ten blocks of ten epochs; SGD learning rate 0.01, batch size 128, block shuffle seeds 17..26.
- Compare held-out cross entropy at epoch 0 and after each block. Select the strictly lowest validation cross entropy; retain earlier checkpoint on a tie. No selection on evaluation win rates.
- Persist initial, selected and final model checkpoints, collected data, full selection history, source SHA-256 and cumulative train/validation seed provenance.
- Do not claim validation metrics of the selected checkpoint are an unbiased final estimate: that validation set participates in checkpoint selection.

## Final Evaluation

- Freeze selection before any final games.
- New board seeds 80000..80099; each swaps seats, 200 games per condition.
- Evaluate n=8,12,22. Size22 remains outside demonstration collection.
- Both original and selected model face random, dual-array teacher and legacy age teacher: six conditions.
- Selected model directly faces original model: seventh condition.
- Total: 7 conditions x 3 sizes x 200 games = 4200 games. All conditions reported, even if selected checkpoint is epoch0.
- Maximum512 flips; truncations remain in all-game denominator, never count as wins.
- Pair-bootstrap2000 resamples, seed7, exploratory95% intervals; no multiple-comparison correction.
- Compare aligned board-pair win fractions for original-vs-selected results against each common opponent. Report direct matchup independently.
- No hyperparameter retries or checkpoint reselection based on final evaluation. More training may regress playing strength despite improved imitation.

## Limitations

Only one warm-start initialization. Same teacher, labels and handcrafted candidate features; random tie labels make exact-label accuracy distinct from strategic agreement. More data and more optimization are changed together, so this is not a pure sample-size ablation. Previous eval ranges60000..60019 and70000..70099 must not be reused for this final evaluation. Gameplay remains unchanged regardless of results.
