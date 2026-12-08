"""Freeze development choices before any test scoring."""
import hashlib
import json
import platform
import subprocess
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import sklearn
from models import forest, matrix, FEATURES, rolling_score
from run_development import ROOT, read_csv

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def verify(root, frozen):
    for name, expected in frozen["files"].items():
        if digest(root/name) != expected:
            raise ValueError(f"Frozen input changed: {name}")
    if frozen["sklearn"] != sklearn.__version__ or frozen["numpy"] != np.__version__:
        raise ValueError("Use the frozen numpy and sklearn versions.")

def freeze(root=ROOT):
    target=root/"config/final_evaluation.json"
    if target.exists():
        frozen=json.loads(target.read_text())
        verify(root,frozen)
        print("Existing final freeze verified; not overwritten.")
        return
    old=json.loads((root/"config/frozen_preprocessing.json").read_text())
    for name,expected in old.items():
        if hashlib.sha256((root/name).read_text(encoding="utf-8").encode()).hexdigest()!=expected:
            raise ValueError(f"Preprocessing changed: {name}")
    cfg=json.loads((root/"config/development.json").read_text())
    settings=json.loads((root/"reports/development/selected_settings.json").read_text())
    manifest=json.loads((root/"reports/development/run_manifest.json").read_text())
    if cfg != manifest["config"]:
        raise ValueError("Development configuration differs from the recorded experiment.")
    if manifest["sklearn"] != sklearn.__version__ or manifest["numpy"] != np.__version__:
        raise ValueError("Reconstruct models with the original development package versions.")
    series=sorted({r["series"] for r in settings})
    keys={(r["series"],r["method"],r["budget"]) for r in settings}
    expected={(s,m,b) for s in series for m in ("rolling_12","rolling_6","persistence","random_forest") for b in cfg["false_episode_budgets"]}
    if keys!=expected or len(keys)!=len(settings) or len(series)!=17:
        raise ValueError("Incomplete or duplicate selected settings.")
    # Reconstruct only the chosen training-fitted forest and verify its saved
    # development predictions before allowing a test evaluation.
    for s in series:
        entries=[r for r in settings if r["series"]==s and r["method"]=="random_forest"]
        params=entries[0]["parameters"]
        if any(r["parameters"]!=params for r in entries):
            raise ValueError("Forest settings differ across budgets.")
        train=read_csv(root/f"data/processed/{s}/train.csv")
        dev=read_csv(root/f"data/processed/{s}/development.csv")
        for window in cfg["rolling_windows"]:
            _,_,floor=rolling_score(train,dev,window,cfg["scale_floor_fraction"])
            if any(r["parameters"]["scale_floor"]!=floor for r in settings if r["series"]==s and r["method"]==f"rolling_{window}"):
                raise ValueError("Saved rolling floor differs from training-derived floor.")
        saved=read_csv(root/f"reports/development/predictions/{s}__random_forest.csv")
        lookup={str(np.datetime64(r["timestamp"],"s")):r for r in dev}
        model=forest(train,None,cfg,params["max_depth"],params["min_samples_leaf"])
        predicted=model.predict(matrix([lookup[str(np.datetime64(r["timestamp"],"s"))] for r in saved]))
        np.testing.assert_allclose(predicted,[float(r["prediction"]) for r in saved],rtol=1e-12,atol=1e-12)
    files=set(old)
    files.update(["config/development.json","reports/development/selected_settings.json",
                  "requirements-lock.txt","src/models.py","src/evaluation.py","src/run_final.py",
                  "src/freeze_final.py","src/run_development.py","src/compare_development.py",
                  "reports/development/run_manifest.json","reports/development/summary.csv"])
    for s in series:
        files.add(f"data/processed/{s}/test.csv")
    revision=subprocess.run(["git","-C",str(root),"rev-parse","HEAD"],capture_output=True,text=True,check=True).stdout.strip()
    frozen=dict(base_git_revision=revision,source_hashes_authoritative=True,created_utc=datetime.now(timezone.utc).isoformat(),config=cfg,
        selected_settings=settings,features=FEATURES,series=series,
        primary_methods=["rolling_12","persistence","random_forest"],
        sensitivity_method="rolling_6",training_policy="train_only_reconstruction",
        test_performance_seen_before_freeze=False,development_prediction_replay_verified=True,
        python=platform.python_version(),numpy=np.__version__,sklearn=sklearn.__version__,
        files={name:digest(root/name) for name in sorted(files)})
    with target.open("x",encoding="utf-8") as stream:
        json.dump(frozen,stream,indent=2)
    print("Frozen settings after verifying 17 reconstructed forests on development predictions.")

if __name__=="__main__":
    freeze()
