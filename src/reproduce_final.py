"""Reproduce frozen results in an isolated directory without overwriting the first run."""
import argparse,json,shutil,tempfile,hashlib
from pathlib import Path
from freeze_final import verify
from run_final import run
from run_development import ROOT,read_csv

def restore_bytes(payload, expected):
    """Accept only byte-identical content or a verified Git newline conversion."""
    lf=payload.replace(b"\r\n",b"\n")
    for candidate in (payload,lf,lf.replace(b"\n",b"\r\n")):
        if hashlib.sha256(candidate).hexdigest()==expected:
            return candidate
    raise ValueError("Frozen content changed beyond line endings.")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",required=True,help="New output directory for a documented reproduction.")
    args=parser.parse_args()
    destination=Path(args.output).resolve()
    if destination.exists():raise FileExistsError("Choose a new reproduction directory.")
    frozen=json.loads((ROOT/"config/final_evaluation.json").read_text())
    with tempfile.TemporaryDirectory(prefix="final-reproduction-") as td:
        root=Path(td)
        for name in list(frozen["files"])+["config/final_evaluation.json"]:
            target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
            payload=(ROOT/name).read_bytes()
            if name in frozen["files"]:
                payload=restore_bytes(payload,frozen["files"][name])
            target.write_bytes(payload)
        verify(root,frozen)
        run(root)
        original=read_csv(ROOT/"reports/final/per_series.csv")
        reproduced=read_csv(root/"reports/final/per_series.csv")
        ignore={"fit_seconds","predict_seconds"}
        comparable=lambda rows:[{k:v for k,v in r.items() if k not in ignore} for r in rows]
        if comparable(original)!=comparable(reproduced):
            raise ValueError("Reproduction differs from the preserved evaluation.")
        destination.parent.mkdir(parents=True,exist_ok=True)
        shutil.copytree(root/"reports/final",destination)
        (destination/"REPRODUCTION.json").write_text(json.dumps({
            "original":"reports/final","non_runtime_metrics_match":True,
            "purpose":"Reproducibility verification only; not an independent evaluation or tuning run."},indent=2))
    print("Reproduction matched; original final results preserved.")
if __name__=="__main__":main()
