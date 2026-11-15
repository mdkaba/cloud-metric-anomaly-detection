"""Run training/development experiments only. No test-data execution option."""
import csv
import hashlib
import json
import platform
from pathlib import Path
import time
import numpy as np
import sklearn
from evaluation import evaluate, calibrate
from models import targets, matrix, forest, rolling_score

ROOT = Path(__file__).resolve().parents[1]

def read_csv(path):
    with path.open(newline='',encoding='utf-8') as stream:
        return list(csv.DictReader(stream))

def write_csv(path, rows, fields=None):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('w',newline='',encoding='utf-8') as stream:
        writer=csv.DictWriter(stream,fieldnames=fields or list(rows[0]))
        writer.writeheader();writer.writerows(rows)

def load_period(root,series,period):
    if period not in ('train','development'):
        raise ValueError('This experiment only permits training and development')
    return read_csv(root/'data/processed'/series/f'{period}.csv')

def run(root=ROOT):
    start_run=time.perf_counter()
    frozen=json.loads((root/'config/frozen_preprocessing.json').read_text())
    for name,digest in frozen.items():
        if hashlib.sha256((root/name).read_text(encoding='utf-8').encode()).hexdigest()!=digest:
            raise ValueError(f'Frozen preprocessing changed: {name}')
    config=json.loads((root/'config/development.json').read_text())
    quality=read_csv(root/'reports/tables/data_quality.csv')
    # Only development annotations and exclusions intersecting development are used.
    annotations=read_csv(root/'reports/tables/annotation_windows.csv')
    splits=read_csv(root/'reports/tables/split_summary.csv')
    out=root/'reports/development';out.mkdir(parents=True,exist_ok=True)
    results=[];candidates=[];episode_rows=[];settings=[];inputs={}
    for item in quality:
        series=item['series'];cadence=float(item['cadence_seconds'])
        train=load_period(root,series,'train');dev=load_period(root,series,'development')
        for period in ('train','development'):
            path=root/'data/processed'/series/f'{period}.csv'
            inputs[str(path.relative_to(root))]=hashlib.sha256(path.read_bytes()).hexdigest()
        windows=[(np.datetime64(r['start'],'s'),np.datetime64(r['end'],'s'))
                 for r in annotations if r['series']==series and r['split']=='development']
        excluded=[(np.datetime64(r['start'],'s'),np.datetime64(r['end'],'s'))
                  for r in annotations if r['series']==series and r['split']=='excluded_boundary']
        times=np.array([r['timestamp'] for r in dev],dtype='datetime64[s]')
        mask=np.array([not any(a<=t<=b for a,b in excluded) for t in times])
        y=targets(dev);eval_times=times[mask]
        expected=next(r for r in splits if r['series']==series and r['split']=='development')
        assert int(mask.sum())==int(expected['scorable_rows'])
        assert len(windows)==int(expected['complete_windows'])
        options=[]
        tick=time.perf_counter()
        pred=np.array([float(r['lag_1']) for r in dev])
        options.append(('persistence',{},pred,np.abs(y-pred),0.0,time.perf_counter()-tick))
        for window in config['rolling_windows']:
            tick=time.perf_counter()
            pred,score,floor=rolling_score(train,dev,window,config['scale_floor_fraction'])
            options.append((f'rolling_{window}',{'window':window,'scale_floor':floor},pred,score,0.0,time.perf_counter()-tick))
        forests=[]
        for depth in config['max_depth']:
            for leaf in config['min_samples_leaf']:
                tick=time.perf_counter();model=forest(train,dev,config,depth,leaf);fit=time.perf_counter()-tick
                tick=time.perf_counter();pred=model.predict(matrix(dev));prediction=time.perf_counter()-tick
                mae=float(np.mean(np.abs(y[mask]-pred[mask])))
                parameters={'max_depth':depth,'min_samples_leaf':leaf}
                forests.append((mae,depth,-leaf,parameters,pred,fit,prediction))
                candidates.append(dict(series=series,**parameters,development_mae=mae,fit_seconds=fit,predict_seconds=prediction))
        chosen=min(forests,key=lambda r:r[:3])
        _,_,_,parameters,pred,fit,prediction=chosen
        options.append(('random_forest',parameters,pred,np.abs(y-pred),fit,prediction))
        for method,parameters,pred,score,fit,prediction in options:
            score=score[mask]
            mae=float(np.mean(np.abs(y[mask]-pred[mask]))) if method in ('persistence','random_forest') else None
            write_csv(out/'predictions'/f'{series}__{method}.csv',[
                dict(timestamp=str(t),observed=float(actual),prediction=float(p),score=float(s))
                for t,actual,p,s in zip(eval_times,y[mask],pred[mask],score)])
            for budget in config['false_episode_budgets']:
                threshold,metrics=calibrate(eval_times,score,cadence,windows,budget,config['minimum_threshold_quantile'])
                for episode in metrics.pop('episodes'):
                    episode_rows.append(dict(series=series,method=method,budget=budget,**episode))
                metrics.pop('detected_indices')
                results.append(dict(series=series,method=method,budget=budget,threshold=threshold,
                    development_mae=mae,fit_seconds=fit,predict_seconds=prediction,**metrics))
                settings.append(dict(series=series,method=method,budget=budget,threshold=threshold,parameters=parameters))
        print(f'Completed {series}',flush=True)
    write_csv(out/'per_series.csv',results)
    write_csv(out/'forest_candidates.csv',candidates)
    write_csv(out/'episodes.csv',episode_rows,fields=['series','method','budget','start','end','kind','window_index'])
    (out/'selected_settings.json').write_text(json.dumps(settings,indent=2)+'\n')
    summary=[]
    for method in ['rolling_12','persistence','random_forest','rolling_6']:
        for budget in config['false_episode_budgets']:
            subset=[r for r in results if r['method']==method and r['budget']==budget]
            events=[r for r in subset if r['total_windows']]
            timed=[r for r in subset if r['mean_detection_minutes'] is not None]
            summary.append(dict(method=method,budget=budget,series=len(subset),event_series=len(events),
                macro_false_episodes_per_day=float(np.mean([r['false_episodes_per_day'] for r in subset])),
                macro_detection_rate=float(np.mean([r['detection_rate'] for r in events])),
                detected_windows=sum(r['detected_windows'] for r in subset),total_windows=sum(r['total_windows'] for r in subset),
                macro_mean_detection_minutes=float(np.mean([r['mean_detection_minutes'] for r in timed])) if timed else None,
                timing_series=len(timed),macro_alert_fraction=float(np.mean([r['alert_fraction'] for r in subset]))))
    write_csv(out/'summary.csv',summary)
    for path in [root/'config/preprocessing.json',root/'config/data_manifest.json',root/'config/development.json',
                 root/'reports/tables/split_summary.csv',root/'reports/tables/annotation_windows.csv']:
        inputs[str(path.relative_to(root))]=hashlib.sha256(path.read_bytes()).hexdigest()
    for path in [root/'src/models.py',root/'src/evaluation.py',root/'src/run_development.py']:
        inputs[str(path.relative_to(root))]=hashlib.sha256(path.read_bytes()).hexdigest()
    manifest=dict(split='development',test_performance_evaluated=False,config=config,inputs=inputs,
        python=platform.python_version(),numpy=np.__version__,sklearn=sklearn.__version__,
        platform=platform.platform(),processor=platform.processor(),elapsed_seconds=time.perf_counter()-start_run)
    (out/'run_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps(summary,indent=2))

if __name__=='__main__':
    run()
