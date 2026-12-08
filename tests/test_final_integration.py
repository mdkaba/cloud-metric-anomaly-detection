"""Synthetic end-to-end fixtures; never reads the real held-out period."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
import sklearn
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from models import FEATURES
from freeze_final import digest
from run_development import read_csv,write_csv
from run_final import run
from export_final_wandb import plan

def fixture(root):
    train=[]
    for i in range(24):
        row={k:1. for k in FEATURES}
        row.update(timestamp=f"2020-01-01T{(i*5)//60:02d}:{(i*5)%60:02d}:00",target=1.)
        train.append(row)
    test=[]
    # Scores at 10:00 and 10:05 are one episode; 10:10 is excluded.
    # A flagged 10:15 must be a new false episode, despite the hidden alert.
    for i,y in enumerate([4.,4.,4.,4.,1.,1.]):
        row={k:1. for k in FEATURES}
        row.update(timestamp=f"2020-01-02T10:{i*5:02d}:00",target=y)
        test.append(row)
    write_csv(root/"data/processed/example/train.csv",train)
    write_csv(root/"data/processed/example/test.csv",test)
    write_csv(root/"reports/tables/data_quality.csv",[dict(series="example",cadence_seconds=300)])
    write_csv(root/"reports/tables/split_summary.csv",[dict(series="example",split="test",scorable_rows=5,complete_windows=1)])
    write_csv(root/"reports/tables/annotation_windows.csv",[
        dict(series="example",split="test",start="2020-01-02T10:00:00",end="2020-01-02T10:05:00"),
        dict(series="example",split="excluded_boundary",start="2020-01-02T10:10:00",end="2020-01-02T10:10:00")])
    settings=[]
    for method in ["rolling_12","persistence","random_forest","rolling_6"]:
        params={"max_depth":2,"min_samples_leaf":1} if method=="random_forest" else (
            {"window":int(method.split("_")[1]),"scale_floor":1.} if method.startswith("rolling") else {})
        settings.append(dict(series="example",method=method,budget=.5,threshold=2.,parameters=params))
    frozen=dict(config=dict(seed=6314,n_estimators=2,false_episode_budgets=[.5],timing_rate_tolerance_per_day=.05),
        selected_settings=settings,series=["example"],
        primary_methods=["rolling_12","persistence","random_forest"],sensitivity_method="rolling_6",
        numpy=np.__version__,sklearn=sklearn.__version__,training_policy="train_only_reconstruction",
        files={str(p.relative_to(root)).replace("\\","/"):digest(p) for p in root.rglob("*.csv")})
    (root/"config").mkdir()
    (root/"config/final_evaluation.json").write_text(json.dumps(frozen))
    return frozen

class FinalIntegrationTests(unittest.TestCase):
    def test_complete_run_has_fixed_thresholds_no_calibration_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);fixture(root)
            with patch("run_development.calibrate",side_effect=AssertionError("Test tuning forbidden")),contextlib.redirect_stdout(io.StringIO()):
                run(root)
            rows=read_csv(root/"reports/final/per_series.csv")
            self.assertEqual(len(rows),4)
            for r in rows:
                self.assertEqual(float(r["threshold"]),2.)
                self.assertEqual(int(r["detected_windows"]),1)
                self.assertEqual(int(r["false_episodes"]),1)
                self.assertEqual(int(r["eligible_readings"]),5)
            timestamp_sets=[{r["timestamp"] for r in read_csv(p)} for p in (root/"reports/final/predictions").glob("*.csv")]
            self.assertTrue(all(s==timestamp_sets[0] for s in timestamp_sets))
            with self.assertRaises(FileExistsError):run(root)
            out,manifest,_,summary=plan(root)
            self.assertEqual(len(summary),4)
            (out/"summary.csv").write_text("changed")
            with self.assertRaises(ValueError):plan(root)
    def test_changed_input_rejected_before_output_creation(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);fixture(root)
            p=root/"data/processed/example/test.csv";p.write_text("changed")
            with self.assertRaises(ValueError):run(root)
            self.assertFalse((root/"reports/final").exists())

if __name__=="__main__":unittest.main()
