# Evaluation protocol for the modelling milestone

The preprocessing split remains 20% training, 40% development and 40% test.
Its feasibility audit used test-window locations/counts, as disclosed in the
data report and acknowledged in the instructor's feedback. The split, input
manifest, audit tables and training/development files are checksum-locked in
`config/frozen_preprocessing.json`. Development runs reject changes to them.
No test predictions or performance are calculated by the development command.

1. Fit a separate forecasting model per series using training CSVs only. Persistence
   predicts `lag_1`; Random Forest uses the lag/rolling predictors. The rolling
   baseline compares the new reading with a preceding rolling centre and spread.
   Scores and alerts are produced after the new reading arrives.
2. Keep model feature selection, hyperparameters, scale floors and alert thresholds
   confined to training/development. Freeze all settings before final testing.
   The preliminary annotation audit is disclosed; do not evaluate test scores
   during development. Do not use annotation-window columns as predictors.
3. Group consecutive flagged eligible readings at the expected cadence into an
   episode. A non-alert, missing interval, excluded interval or split boundary
   ends an episode. Apply the identical rule to all methods. Episodes must not
   bridge periods where predictions are ineligible.
4. Match an episode only when its FIRST alert lies inside a complete annotation
   window (inclusive endpoints). A window receives detection credit once;
   subsequent episodes starting in it are reported as duplicate episodes.
   Episodes beginning outside eligible windows are false episodes, even if
   they continue into a window. Detection time is the first matched episode's
   start relative to the window start, in minutes. This
   is benchmark timing, not time before a real infrastructure failure.
5. Report false alert episodes per eligible monitored day, detected/total complete
   windows, missed windows and timing for matched windows. Exclude the four
   boundary-crossing windows and their exposure consistently. Show detection
   denominators and timing sample sizes; timing alone omits missed anomalies.
6. Compare development operating points at similar false-alert budgets, then
   report the actual achieved test false-alert rates without retuning on test.
   Choose the numeric budgets and a deterministic tie-break before model search.
   If rates cannot be closely matched, report the mismatch rather than claiming
   a matched comparison.
7. Publish per-series results and an equal-weight macro summary. Detection is
   undefined for series without complete windows; exclude those only from the
   detection macro average and disclose its denominator. Keep these series in
   false-alert summaries. Report micro counts as secondary context, not as the
   only comparison. Count metadata alone is not proof of statistical power.

## Initial development experiment

The settings below were recorded before the first development run. Episode
matching follows the saved proposal's first-alert rule; this corrects the
earlier repository draft's any-alert overlap wording. Eligible preprocessing
timestamps require exact cadence, so a gap or removed scoring interval resets
episodes. This also satisfies the proposal's gap reset rule on eligible data.

- Primary baseline: rolling mean and population standard deviation over 12 prior
  readings. Window 6 is reported separately as a sensitivity check.
- Rolling score: absolute deviation divided by the larger of preceding standard
  deviation and a training-derived floor. The floor is 1% of training-target
  standard deviation, at least `max(max(abs(training target)), 1) * 1e-12`.
- Persistence and Random Forest scores: absolute forecast residuals in each
  series' units. Report per-series MAE on the common scoring timestamps; do not
  average unscaled MAE across unlike metrics.
- Random Forest: 100 trees, seed 6314, one CPU worker, bootstrap sampling,
  squared-error criterion, all nine features considered at each split.
  Search depths 4/8 and minimum leaf sizes 1/5 (four fits per series).
  Select minimum development MAE; exact ties prefer smaller depth then larger
  leaves. This is forecast-based model selection; detection results are not
  used to choose the forest configuration.
- Calibrate separate thresholds per series/method at budgets of 0.1, 0.5 and
  1 false episode per eligible monitored day. Search distinct development scores
  at or above the 90th percentile, using `score > threshold`. This restricts
  alerts to at most 10% of scorable readings and prevents a nearly continuous
  alert from appearing attractive solely because it forms few episodes.
- Enumerate candidates because episode counts need not vary monotonically with
  threshold. Revised November 9 after development review: for series with
  development windows, maximize detected windows subject to the budget; ties
  prefer fewer false episodes, fewer flagged readings, then a higher threshold.
  For series without development windows, choose the closest false-alert rate
  below the budget, then fewer flagged readings and a higher threshold. Timing
  is never used for selection. Including the maximum score
  guarantees a no-alert option, including constant-score series.
- Report achieved rates and alert fractions. Short records make low budgets
  coarse; some series can allow no false episodes at 0.1/day. These are budget
  comparisons, not automatically matched-rate comparisons. Compare timing only
  after inspecting achieved rates and preferably on commonly detected windows.

Development results are selected on the same period used for reporting and may
be optimistic. They are not final held-out results. All thresholds and model
settings must be frozen before a separate final-test implementation is used.
Tests cover grouping, gaps/exclusions, boundaries, duplicate alerts, no-event
series, constant scores, exposure and rejection of test-data loading.

## Revision record and paired timing

The initial rule selected the closest false-alert rate below budget and then
the fewest flagged readings. When zero false episodes were allowed, this
preferred no alerts even over useful detections. The initial outputs and source
are archived in `reports/development_initial/`. The revised rule uses development
annotations directly to optimize detection; report that selection optimism and
do not describe improved development counts as independent model improvements.
Forecasts, anomaly scores, model search, features and preprocessing remain fixed.

Compare timing only on windows detected by both methods at the same budget.
The series-specific achieved false rates must differ by at most 0.05 episodes/day
to enter timing summaries. This tolerance was recorded before the revised run.
Keep all common-window pairs in the detailed table with an eligibility flag.
Report the number of excluded pairs, comparable windows and series. Average
paired differences within series first, then equally across series. Negative
B-minus-A minutes means B alerted earlier. Do not infer actual incident lead time
from these annotation-relative comparisons.

## Completed final evaluation

The final freeze is config/final_evaluation.json, created before the first test
scoring on December 7, 2026 (Montreal time). It records all per-series thresholds,
forest parameters, baseline floors, features, source/input hashes and package
versions. Each selected forest was reconstructed on training data only and its
development predictions checked before testing. The final runner never calls
threshold calibration and refuses to overwrite its output directory.

The preserved first test evaluation is reports/final. All three development
budgets were applied unchanged. Test rates can exceed those budgets; the 10%
development candidate constraint is not a cap applied to test readings. Alert
occupancy is reported alongside episode counts to expose prolonged alarms.
Paired timing uses the original 0.05/day rate tolerance and discloses exclusions.

Post-evaluation case selection and distribution diagnostics are explanatory,
not additional model selection. No parameters were changed after test results
were observed. W&B exports operate on saved results; upload retries do not run
evaluation. The original annotation-feasibility inspection of test-window
locations/counts remains disclosed.
