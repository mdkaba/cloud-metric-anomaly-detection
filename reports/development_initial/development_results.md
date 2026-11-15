# Initial development results

These results use development data for model/threshold selection and reporting. They are not held-out estimates. Test performance has not been evaluated.

| Method | Budget/day | Achieved mean false episodes/day | Macro detection | Windows detected |
|---|---:|---:|---:|---:|
| Rolling threshold (12) | 0.1 | 0.000 | 0.0% | 0/13 |
| Rolling threshold (12) | 0.5 | 0.354 | 54.5% | 6/13 |
| Rolling threshold (12) | 1 | 0.883 | 68.2% | 8/13 |
| Persistence | 0.1 | 0.000 | 0.0% | 0/13 |
| Persistence | 0.5 | 0.354 | 63.6% | 8/13 |
| Persistence | 1 | 0.883 | 100.0% | 13/13 |
| Random Forest | 0.1 | 0.000 | 0.0% | 0/13 |
| Random Forest | 0.5 | 0.354 | 72.7% | 9/13 |
| Random Forest | 1 | 0.883 | 100.0% | 13/13 |
| Rolling threshold (6) | 0.1 | 0.000 | 0.0% | 0/13 |
| Rolling threshold (6) | 0.5 | 0.333 | 54.5% | 6/13 |
| Rolling threshold (6) | 1 | 0.862 | 54.5% | 6/13 |

False-alert means include all 17 series; detection means include the 11 development series with complete windows. Rolling window 12 is the primary baseline; window 6 is a sensitivity check.
The three primary methods have identical achieved per-series false-alert rates at budgets 0.5 and 1/day in this run: True. This is an observed development result, not a guarantee for future test data. The window-6 sensitivity has different achieved rates.
At 0.1/day the budget permits zero false episodes on every development series. The tie-break then selects the fewest flagged readings, yielding no alerts. This is a conservative calibration-policy outcome, not evidence that every possible zero-false-alert threshold misses all anomalies.

## Forecasts and computation

Random Forest has lower development MAE than persistence on 12/17 series (0 ties). MAE values remain in per-series units in per_series.csv. The forest configuration was selected by development MAE, not detection rate.
The run fitted 68 forests (100 trees each, one worker). Total recorded forest fitting time: 20.44 seconds. Full experiment elapsed time: 42.26 seconds on Windows-11-10.0.26300-SP0. These measurements describe this machine and run, not a deployment benchmark.

## Cases for qualitative review

Cases use the 0.5/day budget and are selected deterministically: the first series/window in filename/time order in each available outcome category, plus the first false episode. They illustrate behaviour, not its prevalence. Orange shading is an annotation window; red points are alerts. Lines break at gaps in scoring eligibility.

- **all_detect — ec2_cpu_utilization_53ea38**: Rolling threshold (12), Persistence, Random Forest. See figures/case_all_detect.png.
- **disagreement — ec2_cpu_utilization_5f5533**: Persistence, Random Forest. See figures/case_disagreement.png.
- **all_miss — ec2_cpu_utilization_fe7f93**: None. See figures/case_all_miss.png.
- **false_alert — ec2_cpu_utilization_24ae8d**: False episode from Rolling threshold (12). See figures/case_false_alert.png.

The following observations were checked against the first run plots:
- In ec2_cpu_utilization_53ea38, all methods flag the prominent spike near the end of the broad annotation window. Persistence also flags the return from the spike. This shows why episode counts and flagged-reading counts are different.
- In ec2_cpu_utilization_5f5533, the rolling score stays below its selected threshold through the annotated window. Persistence and Random Forest cross their thresholds, but at different timestamps. Detection credit alone does not mean they identified the same change.
- In ec2_cpu_utilization_fe7f93, large visible excursions inside the window still fail to cross the selected thresholds. A conspicuous change in the raw metric is not sufficient under these development-calibrated operating points. The rolling baseline also adapts its mean and spread during the excursion.
- In ec2_cpu_utilization_24ae8d, a downward movement following nearly constant readings causes a rolling-threshold false episode; the forecast methods do not alert in that plotted interval. Low preceding variability can magnify a standardized deviation. False here means unmatched to the benchmark, not a confirmed harmless event.

## Interpretation limits

The development set contains 13 windows. Threshold calibration uses development annotations and the forest search uses development targets, making these selected results optimistic. Low false-alert budgets are coarse on short series. Timing is conditional on detection and should only be compared at similar achieved rates and on commonly detected windows; the summary timing fields alone do not establish which method is faster.

## Remaining implementation

Review the plotted successes and failures, decide whether any development-only changes are justified, then freeze settings. Implement the separate final-test runner only after selection is complete. Produce the combined model-development and qualitative-analysis report from these tables and verified case interpretations.
