"""Describe the completed evaluation; does not fit models or change thresholds."""
import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.ticker import PercentFormatter
from export_final_wandb import plan
from run_development import ROOT,read_csv,write_csv
from freeze_final import digest

METHODS=["rolling_12","persistence","random_forest"]
NAMES={"rolling_12":"Rolling thresholds","persistence":"Persistence","random_forest":"Random Forest"}
COLORS={"rolling_12":"#666666","persistence":"#0072B2","random_forest":"#D55E00"}

def main():
    out,manifest,frozen,summary=plan()
    dest=out/"analysis";dest.mkdir(exist_ok=True)
    figures=dest/"figures";figures.mkdir(exist_ok=True)
    dev=read_csv(ROOT/"reports/development/summary.csv")
    per=read_csv(out/"per_series.csv")
    lookup={(r["series"],r["method"]):r for r in per if float(r["budget"])==.5}
    comparison=[]
    for r in summary:
        d=next(x for x in dev if x["method"]==r["method"] and float(x["budget"])==float(r["budget"]))
        comparison.append(dict(method=r["method"],budget=r["budget"],
            development_detected=d["detected_windows"],test_detected=r["detected_windows"],
            development_total=d["total_windows"],test_total=r["total_windows"],
            development_false_per_day=d["macro_false_episodes_per_day"],
            test_false_per_day=r["macro_false_episodes_per_day"],
            development_macro_detection=d["macro_detection_rate"],
            test_macro_detection=r["macro_detection_rate"],
            test_alert_fraction=r["macro_alert_fraction"],
            test_series_over_budget=r["series_exceeding_development_budget"]))
    write_csv(dest/"development_vs_test.csv",comparison)
    # Numerical audits of every persisted method/budget output.
    expected={(s["series"],s["method"],s["budget"]):s for s in frozen["selected_settings"]}
    assert len(per)==len(expected)
    episodes=read_csv(out/"episodes.csv")
    times_by_series={}
    for r in per:
        key=(r["series"],r["method"],float(r["budget"]))
        assert float(r["threshold"])==expected[key]["threshold"]
        data=read_csv(out/f"predictions/{r['series']}__{r['method']}.csv")
        times=tuple(x["timestamp"] for x in data)
        assert times==times_by_series.setdefault(r["series"],times)
        flags=sum(float(x["score"])>float(r["threshold"]) for x in data)
        assert flags==int(r["alert_readings"])
        es=[e for e in episodes if (e["series"],e["method"],float(e["budget"]))==key]
        assert sum(e["kind"]=="false" for e in es)==int(r["false_episodes"])
        assert sum(e["kind"]=="detection" for e in es)==int(r["detected_windows"])
    # Distribution shifts are descriptive post-evaluation diagnostics.
    shift=[]
    for series in frozen["series"]:
        train=np.array([float(r["target"]) for r in read_csv(ROOT/f"data/processed/{series}/train.csv")])
        for period,folder in [("development",ROOT/"reports/development"),("test",out)]:
            rf=read_csv(folder/f"predictions/{series}__random_forest.csv")
            y=np.array([float(r["observed"]) for r in rf])
            p=np.array([float(r["prediction"]) for r in rf])
            shift.append(dict(series=series,period=period,training_min=float(train.min()),training_max=float(train.max()),
                observed_mean=float(y.mean()),observed_min=float(y.min()),observed_max=float(y.max()),
                forecast_mean=float(p.mean()),fraction_outside_training_range=float(np.mean((y<train.min())|(y>train.max()))),
                random_forest_mae=float(np.mean(np.abs(y-p)))))
    write_csv(dest/"distribution_diagnostics.csv",shift)
    plt.rcParams.update({"font.size":9})
    fig,axes=plt.subplots(1,2,figsize=(9,3.5),sharey=True,layout="constrained")
    for ax,rows,title in zip(axes,[dev,summary],["Development-selected results","Test with unchanged thresholds"]):
        for method in METHODS:
            rs=sorted([r for r in rows if r["method"]==method],key=lambda r:float(r["budget"]))
            ax.plot([float(r["macro_false_episodes_per_day"]) for r in rs],
                    [float(r["macro_detection_rate"]) for r in rs],marker="o",color=COLORS[method],label=NAMES[method])
        ax.set_title(title);ax.set_xlabel("Mean false episodes per monitored day")
        ax.set_ylim(0,1.05);ax.yaxis.set_major_formatter(PercentFormatter(1));ax.grid(alpha=.2)
    axes[0].set_ylabel("Mean fraction of windows detected")
    axes[1].legend(fontsize=8,loc="lower right")
    fig.savefig(figures/"development_vs_test.png",dpi=220);plt.close(fig)
    series=frozen["series"]
    occupancy=np.array([[float(lookup[s,m]["alert_fraction"]) for m in METHODS] for s in series])
    fig,ax=plt.subplots(figsize=(7,5.8),layout="constrained")
    im=ax.imshow(occupancy,aspect="auto",vmin=0,vmax=1,cmap="YlOrRd")
    ax.set_xticks(range(3),[NAMES[m] for m in METHODS])
    ax.set_yticks(range(len(series)),[s.replace("ec2_cpu_utilization_","EC2 CPU ").replace("ec2_disk_write_bytes_","Disk ").replace("rds_cpu_utilization_","RDS CPU ") for s in series],fontsize=7)
    for i in range(len(series)):
        for j in range(3):ax.text(j,i,f"{occupancy[i,j]:.1%}",ha="center",va="center",fontsize=7,color="white" if occupancy[i,j]>.5 else "black")
    fig.colorbar(im,ax=ax,format=PercentFormatter(1),label="Fraction of eligible readings flagged")
    ax.set_title("Test alert occupancy at development budget 0.5/day")
    fig.savefig(figures/"alert_occupancy.png",dpi=220);plt.close(fig)
    windows=read_csv(out/"windows.csv")
    ids=sorted({(r["series"],int(r["window_index"])) for r in windows})
    cases=[]
    for label,target in [("all_detect",3),("all_miss",0)]:
        for s,i in ids:
            rs=[r for r in windows if r["series"]==s and int(r["window_index"])==i and float(r["budget"])==.5 and r["method"] in METHODS]
            if sum(r["detected"]=="True" for r in rs)==target:
                cases.append(dict(case=label,series=s,start=rs[0]["start"],end=rs[0]["end"],selection="first series/window in sorted order"));break
    for label,metric in [("highest_rf_false_rate","false_episodes_per_day"),("highest_rf_occupancy","alert_fraction")]:
        chosen=max((r for r in per if r["method"]=="random_forest" and float(r["budget"])==.5),key=lambda r:float(r[metric]))
        s=chosen["series"];data=read_csv(out/f"predictions/{s}__random_forest.csv")
        cases.append(dict(case=label,series=s,start=data[0]["timestamp"],end=data[-1]["timestamp"],selection=f"largest Random Forest {metric} at budget 0.5; entire test period"))
    all_ann=read_csv(ROOT/"reports/tables/annotation_windows.csv")
    quality={r["series"]:float(r["cadence_seconds"]) for r in read_csv(ROOT/"reports/tables/data_quality.csv")}
    for case in cases:
        s=case["series"];low=np.datetime64(case["start"])-np.timedelta64(60,"m");high=np.datetime64(case["end"])+np.timedelta64(60,"m")
        fig,axes=plt.subplots(3,1,figsize=(8,4.8),sharex=True,sharey=True,layout="constrained")
        for ax,m in zip(axes,METHODS):
            data=read_csv(out/f"predictions/{s}__{m}.csv")
            ts=np.array([r["timestamp"] for r in data],dtype="datetime64[s]")
            keep=(ts>=low)&(ts<=high);ts=ts[keep]
            y=np.array([float(r["observed"]) for r in data])[keep]
            p=np.array([float(r["prediction"]) for r in data])[keep]
            scores=np.array([float(r["score"]) for r in data])[keep]
            flags=scores>float(lookup[s,m]["threshold"])
            gaps=np.r_[False,np.diff(ts).astype("timedelta64[s]").astype(int)!=quality[s]]
            ys=y.copy();ps=p.copy();ys[gaps]=np.nan;ps[gaps]=np.nan
            ax.plot(ts,ys,color="#333333",lw=.8,label="Observed")
            ax.plot(ts,ps,color="#0072B2",ls="--",lw=.8,label="Forecast / rolling mean")
            ax.scatter(ts[flags],y[flags],s=8,color="#D55E00",label="Alert",zorder=3)
            for w in all_ann:
                if w["series"]==s and w["split"]=="test":
                    a,b=np.datetime64(w["start"]),np.datetime64(w["end"])
                    if a<=high and b>=low:ax.axvspan(max(a,low),min(b,high),color="orange",alpha=.15)
            ax.set_ylabel(NAMES[m],fontsize=8);ax.grid(alpha=.15)
        axes[0].legend(ncol=3,fontsize=7)
        axes[-1].xaxis.set_major_formatter(mdates.DateFormatter("%m-%d\n%H:%M"))
        axes[-1].xaxis.set_major_locator(mdates.AutoDateLocator(minticks=4,maxticks=7))
        fig.suptitle(f"{case['case'].replace('_',' ').title()} | {s}\nTest; thresholds fixed at development budget 0.5/day",fontsize=10)
        case["figure"]=f"{case['case']}.png"
        fig.savefig(figures/case["figure"],dpi=200);plt.close(fig)
    write_csv(dest/"cases.csv",cases)
    wins=sum(float(lookup[s,"random_forest"]["test_mae"])<float(lookup[s,"persistence"]["test_mae"]) for s in series)
    detail=dict(audited_method_budget_rows=len(per),shared_scoring_series=len(series),
        random_forest_lower_mae_series=wins,total_series=len(series),
        elapsed_seconds=manifest["elapsed_seconds"],
        forest_fit_seconds=sum(float(lookup[s,"random_forest"]["fit_seconds"]) for s in series),
        case_selection="First sorted window for all-detect/all-miss; maxima for RF failure diagnostics. Illustrative, not prevalence estimates.",
        outputs={str(p.relative_to(dest)):digest(p) for p in dest.rglob("*") if p.is_file() and p.name!="analysis_manifest.json"})
    (dest/"analysis_manifest.json").write_text(json.dumps(detail,indent=2))
    print(json.dumps(detail,indent=2))
    print(json.dumps(cases,indent=2))

if __name__=="__main__":main()
