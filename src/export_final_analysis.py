"""Attach post-evaluation analysis to the existing primary budget-0.5 runs."""
import json
from export_final_wandb import plan,run_id,ENTITY,PROJECT
from freeze_final import digest

def main():
    import wandb
    out,manifest,frozen,_=plan()
    folder=out/"analysis"
    analysis=json.loads((folder/"analysis_manifest.json").read_text())
    for name,h in analysis["outputs"].items():
        if digest(folder/name)!=h:raise ValueError(f"Analysis output changed: {name}")
    receipt=out/"tracking"/"analysis_uploaded.json"
    signature=digest(folder/"analysis_manifest.json")
    if receipt.exists() and json.loads(receipt.read_text()).get("analysis_sha256")==signature:
        print("Analysis already uploaded.");return
    for method in frozen["primary_methods"]:
        rid=run_id(manifest["evaluation_id"],method,.5)
        with wandb.init(entity=ENTITY,project=PROJECT,id=rid,resume="must",mode="online",
                settings=wandb.Settings(x_disable_stats=True),save_code=False) as run:
            run.config.update({"analysis_note":"Post-evaluation diagnostics; no retuning. Figures compare all primary methods."})
            for path in sorted((folder/"figures").glob("*.png")):
                run.log({f"analysis/{path.stem}":wandb.Image(str(path))})
            artifact=wandb.Artifact(manifest["evaluation_id"]+"-analysis",type="analysis",
                metadata={"post_evaluation":True,"retuned":False,"analysis_sha256":signature})
            artifact.add_dir(str(folder))
            artifact.add_file(str(out/"final_results.md"),name="final_results.md")
            saved=run.log_artifact(artifact);saved.wait()
    receipt.parent.mkdir(exist_ok=True)
    receipt.write_text(json.dumps({"analysis_sha256":signature}))
    print("Analysis published to existing runs; test evaluation unchanged.")

if __name__=="__main__":main()
