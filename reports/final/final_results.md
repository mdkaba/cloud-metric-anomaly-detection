# Final held-out evaluation

The final settings were frozen before test performance was calculated. The 17 selected forests were reconstructed using training data only and reproduced their saved development predictions. No model search, threshold recalibration or training-plus-development refit was performed. The test annotation feasibility inspection described in the earlier submission remains disclosed.

## Results

Budgets below are development calibration targets, not guarantees on test data. False rates average all 17 series equally; detection rates average the 11 series with complete test windows. Counts use all 13 complete test windows.

| Method | Development budget/day | Test false episodes/day | Detected windows | Macro detection | Mean alert occupancy |
|---|---:|---:|---:|---:|---:|
| persistence | 0.1 | 0.834 | 9/13 | 68.2% | 0.61% |
| persistence | 0.5 | 1.133 | 9/13 | 68.2% | 0.80% |
| persistence | 1.0 | 1.374 | 10/13 | 72.7% | 1.00% |
| random_forest | 0.1 | 3.465 | 7/13 | 54.5% | 10.50% |
| random_forest | 0.5 | 3.652 | 7/13 | 54.5% | 10.59% |
| random_forest | 1.0 | 3.778 | 8/13 | 59.1% | 10.68% |
| rolling_12 | 0.1 | 0.378 | 5/13 | 45.5% | 0.16% |
| rolling_12 | 0.5 | 0.502 | 6/13 | 50.0% | 0.21% |
| rolling_12 | 1.0 | 0.804 | 7/13 | 54.5% | 0.33% |
| rolling_6 | 0.1 | 0.424 | 5/13 | 36.4% | 0.16% |
| rolling_6 | 0.5 | 0.507 | 5/13 | 36.4% | 0.19% |
| rolling_6 | 1.0 | 0.811 | 7/13 | 50.0% | 0.31% |

At the 0.5 development budget, persistence detects 9/13 windows at 1.133 false episodes/day, Random Forest 7/13 at 3.652/day, and the primary rolling baseline 6/13 at 0.502/day. Random Forest does not retain its development advantage. Persistence has both higher coverage and fewer false episodes than Random Forest at these fixed operating points. Rolling thresholds offer fewer false episodes with lower coverage; these are not matched test-rate comparisons.

## Forecast accuracy and timing

Random Forest has lower test MAE than persistence in 7/17 series, compared with 12/17 during development. Raw MAEs are reported per series because metric units differ. At budget 0.5, persistence and Random Forest share seven detected windows, but only one qualifies for the frozen false-rate tolerance; their timing difference is zero on that one window. No broad timing advantage is established. See paired_timing_summary.csv for all denominators.

## Observed failure patterns

- EC2 CPU 5f5533: all methods detect the annotated window, but Random Forest continues forecasting near 50 after observed values settle near 38. It flags 41.4% of eligible test readings and produces 50.708 false episodes/day. This single series contributes approximately 81.7% of the sum of the Random Forest per-series false rates at budget 0.5. It remains included in the equal-weight summary.
- RDS CPU cc0c53: the observed level rises from roughly 6 to 15 while Random Forest forecasts remain near 6. It flags 58.8% of eligible readings but records only 0.180 false episodes/day because many flags form long episodes. One of its two windows is detected; first-alert matching does not give a second detection merely because the same alert continues into another window. Low episode counts alone can therefore hide prolonged alarms.
- EC2 CPU fe7f93: all methods miss the selected annotated window at budget 0.5. The plotted fluctuations do not cross their frozen thresholds. An annotated anomaly need not look like a single large spike.

The case-selection rules are recorded in analysis/cases.csv. Maximum-failure cases were deliberately selected after evaluation to explain failure modes, not to estimate their prevalence. Distribution diagnostics describe observed changes; they do not establish a unique causal explanation.

## Artifacts and validation

- per_series.csv: all 204 method/budget/series results, including the six-reading sensitivity.
- windows.csv and episodes.csv: detections, misses, duplicates, false episodes and matching details.
- predictions/: all 68 per-reading prediction/score files; retained locally and uploaded as method-specific W&B artifacts, not committed as CSVs.
- analysis/development_vs_test.csv and analysis/figures/: development comparison, occupancy and four representative cases.
- config/final_evaluation.json at repository root: settings, inputs, code hashes and package versions fixed before test scoring.
- run_manifest.json: completed evaluation identity, output hashes and runtime.

The 27 automated checks passed before testing, including synthetic full-run evaluation, rejection of changed frozen inputs, common timestamps, no recalibration and overwrite prevention. An offline W&B smoke run used synthetic data only. A post-run audit checked all 204 rows against the frozen thresholds, saved flags and episodes, and common timestamps across all 17 series. The selected 17 forest fits took about 5.02 seconds; total final evaluation took about 7.20 seconds on this machine. W&B upload time is separate.

## Interpretation limits

Only 13 complete test windows are available, with uneven coverage across series. Threshold selection was informed by development annotations, and the historical benchmark cannot establish production incident detection performance. Alert timing is relative to annotation starts, not real failure onset. Final results, including negative findings and budget overruns, are preserved without retuning.

Implementation and analysis are complete locally. The final academic report, presentation and W&B dashboard layout are separate deliverables.
