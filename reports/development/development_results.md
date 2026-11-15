# Revised development results

These results use development data for model/threshold selection and reporting. They are not held-out estimates. Test performance has not been evaluated.

| Method | Budget/day | Achieved mean false episodes/day | Macro detection | Windows detected |
|---|---:|---:|---:|---:|
| Rolling threshold (12) | 0.1 | 0.000 | 54.5% | 6/13 |
| Rolling threshold (12) | 0.5 | 0.142 | 63.6% | 7/13 |
| Rolling threshold (12) | 1 | 0.379 | 72.7% | 9/13 |
| Persistence | 0.1 | 0.000 | 63.6% | 8/13 |
| Persistence | 0.5 | 0.211 | 95.5% | 12/13 |
| Persistence | 1 | 0.428 | 100.0% | 13/13 |
| Random Forest | 0.1 | 0.000 | 77.3% | 9/13 |
| Random Forest | 0.5 | 0.201 | 100.0% | 13/13 |
| Random Forest | 1 | 0.386 | 100.0% | 13/13 |
| Rolling threshold (6) | 0.1 | 0.000 | 54.5% | 6/13 |
| Rolling threshold (6) | 0.5 | 0.110 | 54.5% | 6/13 |
| Rolling threshold (6) | 1 | 0.347 | 63.6% | 8/13 |

False-alert means include all 17 series; detection means include the 11 development series with complete windows. Rolling window 12 is the primary baseline; window 6 is a sensitivity check.
The three primary methods have identical achieved per-series false-alert rates at budgets 0.5 and 1/day in this run: False. This is an observed development result, not a guarantee for future test data. The window-6 sensitivity has different achieved rates.
Threshold selection maximizes development detections under each budget, then minimizes false episodes and flagged readings. No-event series retain false-rate calibration. See threshold_revision.md for the archived-run comparison and paired timing. At 0.1/day, zero false episodes are allowed on these short series, but useful anomaly detections can now be retained.

## Forecasts and computation

Random Forest has lower development MAE than persistence on 12/17 series (0 ties). MAE values remain in per-series units in per_series.csv. The forest configuration was selected by development MAE, not detection rate.
The run fitted 68 forests (100 trees each, one worker). Total recorded forest fitting time: 21.15 seconds. Full experiment elapsed time: 43.24 seconds on Windows-11-10.0.26300-SP0. These measurements describe this machine and run, not a deployment benchmark.

## Cases for qualitative review

Cases use the 0.5/day budget and are selected deterministically: the first series/window in filename/time order in each available outcome category, plus the first false episode. They illustrate behaviour, not its prevalence. Orange shading is an annotation window; red points are alerts. Lines break at gaps in scoring eligibility.

- **all_detect — ec2_cpu_utilization_53ea38**: Rolling threshold (12), Persistence, Random Forest. See figures/case_all_detect.png.
- **disagreement — ec2_cpu_utilization_5f5533**: Persistence, Random Forest. See figures/case_disagreement.png.
- **false_alert — ec2_cpu_utilization_24ae8d**: False episode from Rolling threshold (12). See figures/case_false_alert.png.

## Interpretation limits

The development set contains 13 windows. Threshold calibration uses development annotations and the forest search uses development targets, making these selected results optimistic. Low false-alert budgets are coarse on short series. Timing is conditional on detection and should only be compared at similar achieved rates and on commonly detected windows; the summary timing fields alone do not establish which method is faster.

## Remaining implementation

Review the plotted successes and failures, decide whether any development-only changes are justified, then freeze settings. Implement the separate final-test runner only after selection is complete. Produce the combined model-development and qualitative-analysis report from these tables and verified case interpretations.
