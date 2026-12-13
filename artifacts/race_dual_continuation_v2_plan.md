# Dual-array continuation v2: frozen plan

This run continues the existing supervised imitation pipeline; it does not switch to least-squares value fitting. Freeze this plan before new collection and final evaluation.

## Data and training
- Source: v1 validation-selected checkpoint `artifacts/race_dual_continuation_v1/relational.npz`; do not alter any earlier artifacts.
- New demonstration seeds 4000..4511 inclusive: 512 board seeds, one game each at n=8 and n=12, 1024 games total; existing deterministic grouped 75/25 train/validation split.
- Keep dual-array-v1 encoder, current dual-array teacher, 16 hidden units, SGD learning rate .01, batch size128, up to100 additional epochs in ten blocks of ten; deterministic block shuffle seeds17..26.
- Include source checkpoint as epoch0 candidate. Select strictly lowest validation cross entropy; ties keep earliest. Freeze selected checkpoint before final evaluation.
- Save an immutable source copy, selected and final checkpoints, demonstrations, metadata and all ten validation metrics. Validate that source hash is unchanged and new seed groups do not overlap any cumulative source train/validation seeds.

## Evaluation
- New board seeds 90000..90099; 100 boards, both seat assignments, 200 games per condition.
- Compare source and selected candidate vs random, dual-array teacher, and legacy teacher, plus candidate directly against source.
- n=8,12,22; total 4200 games; n=22 excluded from demonstrations.
- 512-flip cap; truncations are not wins and stay in denominators.
- Pair bootstrap2000 resamples, seed7; exploratory95% intervals, no multiplicity adjustment. Report paired changes against shared opponents and direct matchup.
- No retraining, checkpoint changes, or stopping based on evaluation outcomes. A lower imitation loss does not guarantee stronger play.

## Freshness
New training seeds do not intersect source seeds 2000..2063 or v1 seeds3000..3511. Evaluation seeds are distinct from prior formal ranges 50000..50019, 60000..60019, 70000..70099, and 80000..80099. If the evaluation set is later used for model decisions, choose another final range.