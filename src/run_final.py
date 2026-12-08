"""Final test evaluation with frozen settings; no threshold calibration or search."""
import json
import time
import platform
from datetime import datetime,timezone
from pathlib import Path
import numpy as np
from models import forest,matrix,targets
from evaluation import evaluate
from run_development import ROOT,read_csv,write_csv
from freeze_final import verify,digest
from compare_development import paired_timing
from itertools import combinations

def score(rows, method, parameters, model=None):
    y=targets(rows)
    if method=="random_forest":
        pred=model.predict(matrix(rows))
    elif method=="persistence":
        pred=np.array([float(r["lag_1"]) for r in rows])
    elif method in ("rolling_6","rolling_12"):
        window=parameters["window"]
        pred=np.array([float(r[f"mean_{window}"]) for r in rows])
        spread=np.array([float(r[f"std_{window}"]) for r in rows])
        return pred,np.abs(y-pred)/np.maximum(spread,parameters["scale_floor"])
    else:
        raise ValueError(f"Unknown method: {method}")
    return pred,np.abs(y-pred)

def summarize(results):
    summary=[]
    for method,budget in sorted({(r["method"],r["budget"]) for r in results}):
        subset=[r for r in results if (r["method"],r["budget"])==(method,budget)]
        events=[r for r in subset if r["total_windows"]]
        summary.append(dict(method=method,budget=budget,series=len(subset),event_series=len(events),
            macro_false_episodes_per_day=float(np.mean([r["false_episodes_per_day"] for r in subset])),
            macro_detection_rate=float(np.mean([r["detection_rate"] for r in events])) if events else None,
            detected_windows=sum(r["detected_windows"] for r in subset),
            total_windows=sum(r["total_windows"] for r in subset),
            missed_windows=sum(r["missed_windows"] for r in subset),
            macro_alert_fraction=float(np.mean([r["alert_fraction"] for r in subset])),
            series_exceeding_development_budget=sum(r["false_episodes_per_day"]>budget+1e-12 for r in subset)))
    return summary

def run(root=ROOT):
    start=time.perf_counter()
    path=root/"config/final_evaluation.json"
    frozen=json.loads(path.read_text())
    verify(root,frozen)
    out=root/"reports/final"
    if out.exists():
        raise FileExistsError("Final output already exists. Preserve the original evaluation; do not overwrite.")
    out.mkdir()
    (out/"STARTED.json").write_text(json.dumps({"started_utc":datetime.now(timezone.utc).isoformat(),"freeze_sha256":digest(path)}))
    cfg=frozen["config"]
    quality={r["series"]:float(r["cadence_seconds"]) for r in read_csv(root/"reports/tables/data_quality.csv")}
    annotations=read_csv(root/"reports/tables/annotation_windows.csv")
    splits=read_csv(root/"reports/tables/split_summary.csv")
    results=[];episodes=[];window_rows=[]
    for series in frozen["series"]:
        train=read_csv(root/f"data/processed/{series}/train.csv")
        test=read_csv(root/f"data/processed/{series}/test.csv")
        chosen=[r for r in frozen["selected_settings"] if r["series"]==series]
        rf=next(r["parameters"] for r in chosen if r["method"]=="random_forest")
        tick=time.perf_counter()
        model=forest(train,None,cfg,rf["max_depth"],rf["min_samples_leaf"])
        fit=time.perf_counter()-tick
        times=np.array([r["timestamp"] for r in test],dtype="datetime64[s]")
        windows=[(np.datetime64(r["start"],"s"),np.datetime64(r["end"],"s")) for r in annotations if r["series"]==series and r["split"]=="test"]
        excluded=[(np.datetime64(r["start"],"s"),np.datetime64(r["end"],"s")) for r in annotations if r["series"]==series and r["split"]=="excluded_boundary"]
        mask=np.array([not any(a<=t<=b for a,b in excluded) for t in times])
        expected=next(r for r in splits if r["series"]==series and r["split"]=="test")
        if int(mask.sum())!=int(expected["scorable_rows"]) or len(windows)!=int(expected["complete_windows"]):
            raise ValueError("Test eligibility differs from frozen split audit.")
        for method in frozen["primary_methods"]+[frozen["sensitivity_method"]]:
            entries=[r for r in chosen if r["method"]==method]
            tick=time.perf_counter()
            pred,scores=score(test,method,entries[0]["parameters"],model)
            prediction_seconds=time.perf_counter()-tick
            pred=pred[mask];scores=scores[mask];y=targets(test)[mask];ts=times[mask]
            write_csv(out/f"predictions/{series}__{method}.csv",[
                dict(timestamp=str(t),observed=float(v),prediction=float(p),score=float(s))
                for t,v,p,s in zip(ts,y,pred,scores)])
            for selected in entries:
                budget=selected["budget"];threshold=selected["threshold"]
                metrics=evaluate(ts,scores,threshold,quality[series],windows)
                ids=metrics.pop("detected_indices")
                es=metrics.pop("episodes")
                episodes.extend(dict(series=series,method=method,budget=budget,**e) for e in es)
                for i,(a,b) in enumerate(windows):
                    first=next((e["start"] for e in es if e["kind"]=="detection" and e["window_index"]==i),None)
                    window_rows.append(dict(series=series,method=method,budget=budget,window_index=i,
                        start=str(a),end=str(b),detected=i in ids,first_alert=first))
                results.append(dict(series=series,method=method,budget=budget,threshold=threshold,
                    test_mae=float(np.mean(np.abs(y-pred))) if method in ("persistence","random_forest") else None,
                    fit_seconds=fit if method=="random_forest" else 0.,predict_seconds=prediction_seconds,
                    missed_windows=len(windows)-len(ids),**metrics))
        print(f"Evaluated {series}",flush=True)
    write_csv(out/"per_series.csv",results)
    write_csv(out/"summary.csv",summarize(results))
    write_csv(out/"episodes.csv",episodes,fields=["series","method","budget","start","end","kind","window_index"])
    write_csv(out/"windows.csv",window_rows,fields=["series","method","budget","window_index","start","end","detected","first_alert"])
    paired=paired_timing(results,episodes,cfg["timing_rate_tolerance_per_day"])
    write_csv(out/"paired_timing.csv",paired,fields=["series","budget","method_a","method_b","window_index","first_alert_a","first_alert_b","false_rate_a","false_rate_b","comparable_rates","b_minus_a_minutes"])
    timing=[]
    for budget in cfg["false_episode_budgets"]:
        for a,b in combinations(frozen["primary_methods"],2):
            common=[r for r in paired if r["budget"]==budget and r["method_a"]==a and r["method_b"]==b]
            matched=[r for r in common if r["comparable_rates"]]
            ss=sorted({r["series"] for r in matched})
            means=[np.mean([r["b_minus_a_minutes"] for r in matched if r["series"]==s]) for s in ss]
            timing.append(dict(budget=budget,method_a=a,method_b=b,common_windows=len(common),
                comparable_windows=len(matched),excluded_rate_mismatch=len(common)-len(matched),
                comparable_series=len(ss),macro_b_minus_a_minutes=float(np.mean(means)) if means else None,
                median_b_minus_a_minutes=float(np.median([r["b_minus_a_minutes"] for r in matched])) if matched else None))
    write_csv(out/"paired_timing_summary.csv",timing)
    manifest=dict(split="test",evaluation_id="final-"+digest(path)[:12],freeze_sha256=digest(path),
        completed_utc=datetime.now(timezone.utc).isoformat(),elapsed_seconds=time.perf_counter()-start,
        python=platform.python_version(),platform=platform.platform(),test_tuning=False,
        numpy=frozen["numpy"],sklearn=frozen["sklearn"],base_git_revision=frozen.get("base_git_revision"),
        source_hashes={n:h for n,h in frozen["files"].items() if n.startswith("src/")},
        training_policy=frozen["training_policy"],
        outputs={str(p.relative_to(out)):digest(p) for p in sorted(out.rglob("*.csv"))})
    (out/"run_manifest.json").write_text(json.dumps(manifest,indent=2))
    print(json.dumps(summarize(results),indent=2))

if __name__=="__main__":
    run()
