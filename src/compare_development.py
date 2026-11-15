"""Compare calibration versions and timing on commonly detected windows only."""
from itertools import combinations
import hashlib
import json
import numpy as np
from run_development import ROOT,read_csv,write_csv

def paired_timing(per,episodes,tolerance):
    rows=[]
    methods=['rolling_12','persistence','random_forest']
    rates={(r['series'],r['method'],float(r['budget'])):float(r['false_episodes_per_day']) for r in per}
    detections={}
    for e in episodes:
        if e['kind']=='detection':
            detections[e['series'],e['method'],float(e['budget']),e['window_index']]=np.datetime64(e['start'],'s')
    for series in sorted({r['series'] for r in per}):
        for budget in sorted({float(r['budget']) for r in per}):
            for a,b in combinations(methods,2):
                ids_a={k[3] for k in detections if k[:3]==(series,a,budget)}
                ids_b={k[3] for k in detections if k[:3]==(series,b,budget)}
                rate_a=rates[series,a,budget];rate_b=rates[series,b,budget]
                for window in sorted(ids_a & ids_b):
                    ta=detections[series,a,budget,window];tb=detections[series,b,budget,window]
                    rows.append(dict(series=series,budget=budget,method_a=a,method_b=b,
                        window_index=window,first_alert_a=str(ta),first_alert_b=str(tb),
                        false_rate_a=rate_a,false_rate_b=rate_b,
                        comparable_rates=abs(rate_a-rate_b)<=tolerance+1e-12,
                        b_minus_a_minutes=float((tb-ta)/np.timedelta64(1,'m'))))
    return rows

def main():
    out=ROOT/'reports/development';old=ROOT/'reports/development_initial'
    cfg=json.loads((ROOT/'config/development.json').read_text())
    per=read_csv(out/'per_series.csv');episodes=read_csv(out/'episodes.csv')
    paired=paired_timing(per,episodes,cfg['timing_rate_tolerance_per_day'])
    write_csv(out/'paired_timing.csv',paired,fields=['series','budget','method_a','method_b','window_index','first_alert_a','first_alert_b','false_rate_a','false_rate_b','comparable_rates','b_minus_a_minutes'])
    summary=[]
    for budget in cfg['false_episode_budgets']:
        for a,b in combinations(['rolling_12','persistence','random_forest'],2):
            all_common=[r for r in paired if r['budget']==budget and r['method_a']==a and r['method_b']==b]
            matched=[r for r in all_common if r['comparable_rates']]
            series=sorted({r['series'] for r in matched})
            macro=[np.mean([r['b_minus_a_minutes'] for r in matched if r['series']==s]) for s in series]
            summary.append(dict(budget=budget,method_a=a,method_b=b,common_windows=len(all_common),
                comparable_windows=len(matched),excluded_rate_mismatch=len(all_common)-len(matched),
                comparable_series=len(series),macro_b_minus_a_minutes=float(np.mean(macro)) if macro else None,
                median_b_minus_a_minutes=float(np.median([r['b_minus_a_minutes'] for r in matched])) if matched else None))
    write_csv(out/'paired_timing_summary.csv',summary)
    changed=[]
    files=list((out/'predictions').glob('*.csv'))
    for path in files:
        if hashlib.sha256(path.read_bytes()).digest()!=hashlib.sha256((old/'predictions'/path.name).read_bytes()).digest():
            changed.append(path.name)
    assert len(files)==68 and not changed, f'Forecast/score changes: {changed}'
    previous=read_csv(old/'summary.csv');current=read_csv(out/'summary.csv')
    lines=['# Development threshold revision','',
        'Revised November 9, 2026 after reviewing development results. The original run, configuration and source are preserved in reports/development_initial/. The split and all 68 saved prediction/score files are unchanged; only threshold selection differs. Test performance remains unevaluated.','',
        'For series with development events, selection now maximizes detected windows within the false-episode budget. Ties prefer fewer false episodes, fewer flagged readings and a higher threshold. For series without events, retain the closest false rate below budget, then fewer flagged readings and a higher threshold. The 90th-percentile candidate restriction and 10% alert-occupancy limit are unchanged.','',
        'This change was motivated by the first rule preferring no alerts over useful zero-false-alert detections. It uses development labels more directly and therefore increases selection optimism. It is not independent evidence that the models improved.','',
        '| Method | Budget/day | Previous detected | Revised detected | Previous false/day | Revised false/day |',
        '|---|---:|---:|---:|---:|---:|']
    for r in current:
        prev=next(p for p in previous if p['method']==r['method'] and p['budget']==r['budget'])
        lines.append(f"| {r['method']} | {r['budget']} | {prev['detected_windows']}/13 | {r['detected_windows']}/13 | {float(prev['macro_false_episodes_per_day']):.3f} | {float(r['macro_false_episodes_per_day']):.3f} |")
    lines+=['','## Paired detection timing','',
        f"Pair only windows detected by both methods at the same budget. Include a pair in timing summaries only when the series-specific achieved false rates differ by at most {cfg['timing_rate_tolerance_per_day']} episodes/day. This tolerance was fixed before the revised run; mismatches remain visible in paired_timing.csv. First-alert differences use the same window, so no assumption about actual incident onset is needed.",
        'Negative B-minus-A values mean method B alerted earlier. The macro mean first averages windows within each series, then averages series equally. Timing remains conditional on common detections and cannot replace missed-window counts.','',
        '| Budget | A | B | Common windows | Comparable windows | Series | Macro B minus A minutes |',
        '|---|---|---|---:|---:|---:|---:|']
    for r in summary:
        value='undefined' if r['macro_b_minus_a_minutes'] is None else f"{r['macro_b_minus_a_minutes']:.1f}"
        lines.append(f"| {r['budget']} | {r['method_a']} | {r['method_b']} | {r['common_windows']} | {r['comparable_windows']} | {r['comparable_series']} | {value} |")
    lines+=['','Do not rank detectors from detection counts alone when achieved false rates differ. These comparisons describe development-selected operating points; a final held-out assessment is still required.']
    (out/'threshold_revision.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print('Verified 68 unchanged prediction files; wrote calibration comparison and paired timing')

if __name__=='__main__': main()
