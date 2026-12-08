# Evaluating Forecast-Based Alerts for Cloud Infrastructure Monitoring

Individual COEN 6314 project by Mamadou Kaba. Compare rolling statistical
thresholds, persistence forecasts and Random Forest forecasts on AWS monitoring
time series from the Numenta Anomaly Benchmark (NAB).

Forecast residuals detect unusual readings **after they arrive**. This project
does not predict future failures or equate benchmark annotations with incidents.

## Run the preprocessing milestone

Python 3.11 or newer; no external packages or AWS account needed:

```powershell
python src/download_data.py
python src/prepare_data.py
python -m unittest discover -s tests -p test_preprocessing.py -v
```

Run commands from this repository. The first command needs internet access on
first use. It downloads the exact NAB revision in `config/data_manifest.json`
and verifies SHA-256 checksums. Subsequent runs can use verified local files.

## Run the development comparison

Use Python 3.12 (the verified environment) and install the modelling dependencies:

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
.venv/Scripts/python.exe -m unittest discover -s tests -v
.venv/Scripts/python.exe src/run_development.py
.venv/Scripts/python.exe src/plot_development.py
.venv/Scripts/python.exe src/compare_development.py
```

For the exact package versions used in the recorded run, install
`requirements-lock.txt` instead. The experiment loads only training and
development feature files. It verifies frozen preprocessing checksums before
running and has no test-evaluation option. The earlier annotation feasibility
audit inspected test-window counts/locations; no test performance is evaluated.
See `reports/evaluation_protocol.md` for the selection and scoring rules.

## Outputs

- `data/raw/`: original data, annotations, source README and MIT license.
- `data/processed/<series>/`: chronological train/development/test feature CSVs
  and a separate evaluation eligibility mask. Raw/processed data are ignored by Git.
- `reports/tables/`: reproducible quality, event-count and split audits.
- `reports/data_collection_and_preprocessing.md`: findings and preparation decisions.
- `config/preprocessing.json`: frozen initial split and feature choices.
- `reports/development/`: development results, selected settings, runtime and
  input hashes, comparison plots and illustrative cases.
- `reports/development/threshold_revision.md`: calibration revision and paired
  timing on commonly detected windows at comparable false-alert rates.
- `reports/development_initial/`: preserved first run and its source/configuration.
- `reports/development/predictions/`: reproducible per-reading outputs, ignored
  by Git; regenerate with the development command.

`target` is the reading being forecast, never an input feature. Anomaly labels
are kept separate. Use the lag/mean/std columns as predictors. Each series has its own model; metrics with different units are not pooled.

## Implementation

Completed: dataset download and checksum verification, data-quality audit,
duplicate handling, lag and rolling features, chronological splits, three
alerting methods, shared episode scoring, development selection, plots and
qualitative review. The progress report has been drafted.

Completed final stage: frozen settings, development replay checks, held-out test
evaluation, per-series results, paired timing and diagnostic plots.

Remaining: final report, presentation and dashboard layout.

## Source and reuse

Source: https://github.com/numenta/NAB, `data/realAWSCloudwatch` and
`labels/combined_windows.json`. The source repository supplies an MIT license;
the downloader retains it with the raw data. Preserve its copyright and
permission notice when redistributing source material.

Reference: Ahmad, S., Lavin, A., Purdy, S., & Agha, Z. (2017).
Unsupervised real-time anomaly detection for streaming data. Neurocomputing.
https://doi.org/10.1016/j.neucom.2017.04.070

## Optional experiment tracking

The W&B exporter imports the saved development results without retraining models
or opening test data. W&B is optional and is not needed to reproduce the analysis.

Install the separate tracking dependency and validate the export:

```powershell
.venv/Scripts/python.exe -m pip install -r requirements-tracking.txt
.venv/Scripts/python.exe src/export_wandb.py --dry-run
.venv/Scripts/python.exe src/export_wandb.py --mode offline
```

For an online export, authenticate locally with W&B, then supply your workspace:

```powershell
.venv/Scripts/wandb.exe login
.venv/Scripts/python.exe src/export_wandb.py --mode online --entity YOUR_WORKSPACE
```

Never commit API keys. Offline tracking files are ignored by Git.
The export includes summary metrics, per-series results, forest candidates,
paired timing, case figures and versioned evidence files. Source hashes identify
the imported experiment; repeated exports create separate tracking runs.
The tracking run duration is upload time, not model fitting time; use the original
run manifest for experiment timing. Development results remain explicitly labelled
as selected on development data. Final-test export will be added with the separate
final evaluation pipeline after settings are frozen.


## Final held-out evaluation

The completed evaluation is in reports/final/final_results.md. Settings were
frozen before test scoring. The test results were not used for tuning.

```powershell
.venv/Scripts/python.exe -m unittest discover -s tests -v
.venv/Scripts/python.exe src/freeze_final.py
.venv/Scripts/python.exe src/run_final.py
.venv/Scripts/python.exe src/analyze_final.py
```

The freeze command validates an existing freeze rather than replacing it.
The test runner refuses to overwrite reports/final, including an interrupted
run. Reproducing the recorded evaluation requires a separate clean checkout
with the recorded inputs, package versions and exact source files; preserve
the committed results before running. The SHA-256 manifest checks exact bytes.
Do not delete or overwrite the original result to experiment with test-driven
changes. Analysis can be regenerated from the saved predictions without fitting
models or selecting thresholds.

### Final W&B runs

The exporter reads saved results only. One run per method and development budget
uses consistent metric names, with a common evaluation group. The rolling-six
runs are tagged as sensitivity checks. Model settings and thresholds are stored
per series; predictions and evidence are versioned artifacts. Run duration is
upload time; metrics/training_fit_seconds and metrics/prediction_seconds come
from the actual evaluation and are shared across budget runs.

```powershell
.venv/Scripts/python.exe src/export_final_wandb.py --dry-run
.venv/Scripts/python.exe src/export_final_wandb.py --mode online
.venv/Scripts/python.exe src/export_final_wandb.py --verify
```

Offline mode is the default. Online exports use stable run IDs and local upload
receipts so interrupted exports can resume without creating new runs. Verification
is separate because server indexing can lag behind successful uploads. Receipts
and prediction CSVs are local-only; prediction artifacts retain NAB's license.
Never run a new evaluation solely to retry an upload.

Project: https://forge.coreweave.com/wandb/mdkaba-concordia-university/cloud-metric-anomaly-detection

To reproduce the final results without touching the preserved original:

```powershell
.venv/Scripts/python.exe src/reproduce_final.py --output tmp/final-reproduction
```

This uses an isolated copy of the frozen inputs and checks that all non-runtime
per-series metrics match. Git line-ending conversions are restored only when
the reconstructed bytes exactly match the original frozen SHA-256; other
content changes are rejected. It is a reproducibility check, not another independent
test evaluation. Choose a new output directory for each documented reproduction.

After generating the analysis, attach its figures and versioned files to the
existing primary 0.5-budget W&B runs:

```powershell
.venv/Scripts/python.exe src/export_final_analysis.py
```
