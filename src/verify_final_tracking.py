"""Verify persisted W&B final metrics, table contents, histories and artifacts."""
import json
from datetime import datetime,timezone
from pathlib import Path
from export_final_wandb import plan,run_id,subset,verify_remote,ENTITY,PROJECT
from export_wandb import value
from run_development import read_csv
from freeze_final import digest

def main():
    import wandb
    out,manifest,frozen,summary=plan()
    api=wandb.Api()
    local=read_csv(out/"per_series.csv")
    verified=[]
    for row in summary:
        method=row["method"];budget=float(row["budget"])
        rid=run_id(manifest["evaluation_id"],method,budget)
        per=subset(local,method,budget)
        metrics={k:value(v) for k,v in row.items() if k not in ("method","budget")}
        remote=verify_remote(api,ENTITY,PROJECT,rid,metrics,len(per))
        key="metrics/detected_windows"
        if not any(r.get(key)==metrics["detected_windows"] for r in remote.scan_history(keys=[key])):
            raise ValueError(f"Metric missing from history: {rid}")
        entry=remote.summary["per_series"]
        downloaded=remote.file(entry["path"]).download(root=str(out.parents[1]/"tmp/verify-final"/rid),replace=True)
        table=json.loads(Path(downloaded.name).read_text())
        cols=list(per[0])
        assert table["columns"]==cols
        assert table["data"]==[[value(r[k]) for k in cols] for r in per]
        verified.append(dict(run_id=rid,method=method,budget=budget,verified_table_rows=len(per)))
        print("Verified remote contents and history",method,budget,flush=True)
    predictions={}
    for method in frozen["primary_methods"]+[frozen["sensitivity_method"]]:
        artifact=api.artifact(f"{ENTITY}/{PROJECT}/{manifest['evaluation_id']}-{method}-predictions:latest")
        names=set(artifact.manifest.entries)
        expected={p.name for p in (out/"predictions").glob(f"*__{method}.csv")}
        assert expected.issubset(names) and "NAB_LICENSE" in names
        assert artifact.state=="COMMITTED"
        predictions[method]=len(expected)
    analysis=api.artifact(f"{ENTITY}/{PROJECT}/{manifest['evaluation_id']}-analysis:latest")
    assert analysis.state=="COMMITTED"
    assert len([n for n in analysis.manifest.entries if n.endswith(".png")])==6
    result=dict(verified_utc=datetime.now(timezone.utc).isoformat(),evaluation_id=manifest["evaluation_id"],
                runs=verified,prediction_files=predictions,analysis_figures=6)
    (out/"tracking_verification.json").write_text(json.dumps(result,indent=2))
    plan()  # Verify tracking did not modify the evaluation files.
    print("All published final results verified.")
if __name__=="__main__":main()
