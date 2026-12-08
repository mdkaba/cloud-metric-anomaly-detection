"""Export saved development results to W&B without retraining or reading test data."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TABLES = ("summary.csv", "per_series.csv", "forest_candidates.csv",
          "paired_timing_summary.csv", "cases.csv")
FILES = TABLES + ("run_manifest.json", "selected_settings.json", "threshold_revision.md")

def value(text):
    if text == "":
        return None
    try:
        return float(text) if any(c in text for c in ".eE") else int(text)
    except ValueError:
        return text

def prepare(root=ROOT):
    folder = root / "reports/development"
    manifest = json.loads((folder / "run_manifest.json").read_text())
    if manifest.get("split") != "development" or manifest.get("test_performance_evaluated") is not False:
        raise ValueError("Only a development-only run can be imported with this command.")
    tables = {}
    for name in TABLES:
        with (folder / name).open(newline="", encoding="utf-8") as stream:
            reader = csv.reader(stream)
            columns = next(reader)
            tables[name] = (columns, [[value(cell) for cell in row] for row in reader])
    hashes = {name: hashlib.sha256((folder / name).read_bytes()).hexdigest() for name in FILES}
    identity = hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()[:12]
    return folder, manifest, tables, hashes, identity

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default="cloud-metric-anomaly-detection")
    parser.add_argument("--entity", default="mdkaba-concordia-university")
    parser.add_argument("--mode", choices=("offline", "online"), default="offline")
    parser.add_argument("--resume-run", help="Resume an existing online run to repair an export.")
    parser.add_argument("--dry-run", action="store_true", help="Validate inputs without W&B or network access.")
    args = parser.parse_args()
    if args.resume_run and args.mode != "online":
        parser.error("--resume-run requires --mode online")
    folder, manifest, tables, hashes, identity = prepare()
    if args.dry_run:
        print(json.dumps({"source": str(folder), "source_id": identity,
                         "table_rows": {k: len(v[1]) for k, v in tables.items()},
                         "test_data_read": False}, indent=2))
        return
    try:
        import wandb
    except ImportError:
        raise SystemExit("Install requirements-tracking.txt before exporting to W&B.")
    config = {**manifest["config"], "evaluation_split": "development",
              "source_id": identity, "source_hashes": hashes,
              "imported_saved_results": True,
              "selection_optimism": "Model and threshold selection used this development period."}
    # Export time is not experiment runtime. The original manifest preserves runtime.
    with wandb.init(project=args.project, entity=args.entity, mode=args.mode,
                    id=args.resume_run, resume="must" if args.resume_run else None,
                    settings=wandb.Settings(x_disable_stats=True),
                    name=f"development-import-{identity}", job_type="results-import",
                    tags=["development", "detection-first-v2", "saved-results"],
                    config=config, save_code=False) as run:
        metrics = {}
        for name, (columns, rows) in tables.items():
            run.log({name.removesuffix(".csv"): wandb.Table(columns=columns, data=rows)})
        columns, rows = tables["summary.csv"]
        for values in rows:
            row = dict(zip(columns, values))
            prefix = f"development/{row['method']}/budget_{row['budget']}"
            for key in ("macro_false_episodes_per_day", "macro_detection_rate",
                        "detected_windows", "total_windows", "macro_alert_fraction"):
                metrics[f"{prefix}/{key}"] = row[key]
        run.log(metrics)  # A single evaluation snapshot, not training epochs.
        names = ["rolling_12", "persistence", "random_forest"]
        records = [dict(zip(columns, values)) for values in rows]
        xs = [[r["macro_false_episodes_per_day"] for r in records if r["method"] == m] for m in names]
        ys = [[r["macro_detection_rate"] for r in records if r["method"] == m] for m in names]
        run.log({"comparison/detection_vs_false_alerts": wandb.plot.line_series(
            xs=xs, ys=ys, keys=names, title="Development coverage vs achieved false-alert rate",
            xname="False episodes per monitored day")})
        for name in ("development_tradeoff_report.png", "report_case_all_detect.png",
                     "report_case_disagreement.png", "report_case_false_alert.png"):
            path = folder / "figures" / name
            if path.exists():
                run.log({f"figures/{path.stem}": wandb.Image(str(path))})
        artifact = wandb.Artifact(f"development-evidence-{identity}", type="evaluation",
                                 metadata={"split": "development", "source_id": identity})
        for name in FILES:
            artifact.add_file(str(folder / name), name=name)
        saved = run.log_artifact(artifact)
        if args.mode == "online":
            saved.wait()
        print(f"Export complete: {run.url or 'offline run saved locally; sync when ready'}")

if __name__ == "__main__":
    main()
