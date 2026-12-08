"""Export persisted final results as comparable method/budget runs; never evaluates data."""
import argparse
import hashlib
import json
from pathlib import Path
from run_development import ROOT, read_csv
from freeze_final import digest
from export_wandb import value

ENTITY = "mdkaba-concordia-university"
PROJECT = "cloud-metric-anomaly-detection"

def plan(root=ROOT):
    out = root / "reports/final"
    manifest = json.loads((out / "run_manifest.json").read_text())
    freeze = root / "config/final_evaluation.json"
    if manifest.get("split") != "test" or manifest.get("test_tuning") is not False:
        raise ValueError("Expected a completed frozen final evaluation.")
    if digest(freeze) != manifest["freeze_sha256"]:
        raise ValueError("Freeze differs from the evaluated configuration.")
    for name, expected in manifest["outputs"].items():
        if digest(out / name) != expected:
            raise ValueError(f"Evaluation output changed: {name}")
    return out, manifest, json.loads(freeze.read_text()), read_csv(out / "summary.csv")

def run_id(evaluation_id, method, budget):
    return hashlib.sha256(f"{evaluation_id}/{method}/{float(budget)}".encode()).hexdigest()[:16]

def subset(rows, method, budget):
    return [r for r in rows if r["method"] == method and float(r["budget"]) == budget]

def verify_remote(api, entity, project, rid, expected_metrics, expected_rows):
    remote = api.run(f"{entity}/{project}/{rid}")
    actual = dict(remote.summary)
    for key, expected in expected_metrics.items():
        if expected is not None and actual.get(f"metrics/{key}") != expected:
            raise ValueError(f"Remote metric missing or different: {rid}/{key}")
    entry = actual.get("per_series")
    if entry is None or entry["nrows"] != expected_rows:
        raise ValueError(f"Remote per-series table missing or incomplete: {rid}")
    return remote

def export(root=ROOT, mode="offline", entity=ENTITY, project=PROJECT, only_method=None):
    import wandb
    out, manifest, frozen, summary = plan(root)
    per_all = read_csv(out / "per_series.csv")
    receipt_dir = out / "tracking" / entity / project
    for row in summary:
        method = row["method"]
        if only_method and method != only_method:
            continue
        budget = float(row["budget"])
        rid = run_id(manifest["evaluation_id"], method, budget)
        receipt = receipt_dir / f"{rid}.json"
        metrics = {k: value(v) for k, v in row.items() if k not in ("method", "budget")}
        per = subset(per_all, method, budget)
        # Runtimes belong to the original evaluation, not the upload process.
        metrics["training_fit_seconds"] = sum(float(r["fit_seconds"]) for r in per)
        metrics["prediction_seconds"] = sum(float(r["predict_seconds"]) for r in per)
        if mode == "online" and receipt.exists():
            print("Already uploaded (verification is a separate step)", rid)
            continue
        config = dict(split="test", method=method, development_budget=budget,
            evaluation_id=manifest["evaluation_id"], freeze_sha256=manifest["freeze_sha256"],
            training_policy=frozen["training_policy"], seed=frozen["config"]["seed"],
            features=frozen.get("features", []), n_estimators=frozen["config"]["n_estimators"] if method == "random_forest" else None,
            selected_series_settings=[s for s in frozen["selected_settings"] if s["method"] == method and s["budget"] == budget],
            sensitivity_only=method == "rolling_6", imported_saved_results=True,
            source_git_revision=frozen.get("base_git_revision"),
            timing_note="Fit and prediction timings are shared across budget runs; do not sum across budgets.")
        with wandb.init(entity=entity, project=project, id=rid,
                resume="allow" if mode == "online" else None, mode=mode,
                group=manifest["evaluation_id"], job_type="final-evaluation",
                name=f"test-{method}-budget-{budget:g}", config=config,
                tags=["test", method, "sensitivity" if method == "rolling_6" else "primary"],
                settings=wandb.Settings(x_disable_stats=True), save_code=False) as run:
            run.define_metric("evaluation_snapshot")
            run.define_metric("metrics/*", step_metric="evaluation_snapshot")
            run.log({"evaluation_snapshot": 0, **{f"metrics/{k}": v for k, v in metrics.items()}})
            for name in ("per_series", "windows", "episodes"):
                all_rows = per if name == "per_series" else subset(read_csv(out / f"{name}.csv"), method, budget)
                if all_rows:
                    columns = list(all_rows[0])
                    run.log({name: wandb.Table(columns=columns,
                        data=[[value(r[k]) for k in columns] for r in all_rows])})
            evidence = wandb.Artifact(manifest["evaluation_id"] + "-evidence", type="evaluation")
            evidence.add_file(str(root / "config/final_evaluation.json"), name="final_evaluation.json")
            for name in ("summary.csv", "per_series.csv", "episodes.csv", "windows.csv",
                         "paired_timing.csv", "paired_timing_summary.csv", "run_manifest.json"):
                evidence.add_file(str(out / name), name=name)
            saved = run.log_artifact(evidence)
            predictions = wandb.Artifact(f'{manifest["evaluation_id"]}-{method}-predictions',
                                        type="predictions", metadata={"split": "test", "method": method})
            for path in sorted((out / "predictions").glob(f"*__{method}.csv")):
                predictions.add_file(str(path), name=path.name)
            # These files reproduce benchmark readings; retain upstream permitted-use notice.
            license_path = root / "data/raw/LICENSE.txt"
            if license_path.exists():
                predictions.add_file(str(license_path), name="NAB_LICENSE")
            prediction_artifact = run.log_artifact(predictions)
            if mode == "online":
                saved.wait()
                prediction_artifact.wait()
        if mode == "online":
            receipt_dir.mkdir(parents=True, exist_ok=True)
            receipt.write_text(json.dumps(dict(run_id=rid, entity=entity, project=project,
                                               freeze_sha256=manifest["freeze_sha256"], status="uploaded")))
        print("Exported", method, budget, rid, flush=True)
    print("Tracking export complete; local final evaluation unchanged.")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["offline", "online"], default="offline")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--verify", action="store_true", help="Verify remote runs without re-uploading or evaluating.")
    parser.add_argument("--entity", default=ENTITY)
    parser.add_argument("--project", default=PROJECT)
    parser.add_argument("--method", choices=["rolling_12", "persistence", "random_forest", "rolling_6"])
    args = parser.parse_args()
    if args.dry_run:
        _, manifest, _, summary = plan()
        print(json.dumps({"group": manifest["evaluation_id"], "runs": len(summary), "evaluation_executed": False}))
        return
    if args.verify:
        import wandb
        api=wandb.Api()
        out,manifest,_,summary=plan()
        per_all=read_csv(out/"per_series.csv")
        for row in summary:
            method=row["method"];budget=float(row["budget"])
            rid=run_id(manifest["evaluation_id"],method,budget)
            metrics={k:value(v) for k,v in row.items() if k not in ("method","budget")}
            verify_remote(api,args.entity,args.project,rid,metrics,len(subset(per_all,method,budget)))
            print("Verified",method,budget,rid,flush=True)
        return
    export(mode=args.mode, entity=args.entity, project=args.project, only_method=args.method)

if __name__ == "__main__":
    main()
