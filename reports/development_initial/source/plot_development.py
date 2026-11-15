"""Create development comparison and illustrative cases from saved results."""
from datetime import datetime, timedelta
import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from run_development import ROOT, read_csv, write_csv
from evaluation import evaluate

METHODS=['rolling_12','persistence','random_forest']
NAMES={'rolling_12':'Rolling threshold (12)','rolling_6':'Rolling threshold (6)',
       'persistence':'Persistence','random_forest':'Random Forest'}

def main():
    out=ROOT/'reports/development';figures=out/'figures';figures.mkdir(exist_ok=True)
    summary=read_csv(out/'summary.csv');per=read_csv(out/'per_series.csv')
    fig,ax=plt.subplots(figsize=(7.5,4.3),layout='constrained')
    for method in METHODS+['rolling_6']:
        rows=[r for r in summary if r['method']==method]
        ax.plot([float(r['macro_false_episodes_per_day']) for r in rows],
                [float(r['macro_detection_rate']) for r in rows],
                'o--' if method=='rolling_6' else 'o-',label=NAMES[method])
    ax.set(xlabel='Mean false alert episodes per eligible day (17 series)',
           ylabel='Mean fraction of windows detected (11 event series)',ylim=(-.03,1.07),
           title='Development budgets: 0.1, 0.5 and 1 false episode/day')
    ax.grid(alpha=.2);ax.legend(fontsize=8)
    fig.savefig(figures/'development_tradeoff.png',dpi=170);plt.close(fig)

    annotations=[r for r in read_csv(ROOT/'reports/tables/annotation_windows.csv') if r['split']=='development']
    quality={r['series']:float(r['cadence_seconds']) for r in read_csv(ROOT/'reports/tables/data_quality.csv')}
    lookup={(r['series'],r['method']):r for r in per if float(r['budget'])==.5}
    cached={};events=[];false_cases=[]
    for series in sorted(quality):
        windows=[(np.datetime64(r['start'],'s'),np.datetime64(r['end'],'s')) for r in annotations if r['series']==series]
        outcomes={}
        for method in METHODS:
            rows=read_csv(out/'predictions'/f'{series}__{method}.csv')
            times=np.array([r['timestamp'] for r in rows],dtype='datetime64[s]')
            scores=np.array([float(r['score']) for r in rows])
            result=evaluate(times,scores,float(lookup[series,method]['threshold']),quality[series],windows)
            outcomes[method]=result
            cached[series,method]=(rows,times,scores)
            for episode in result['episodes']:
                if episode['kind']=='false':
                    false_cases.append((series,np.datetime64(episode['start'],'s'),method))
        for i,(start,end) in enumerate(windows):
            detected=[m for m in METHODS if i in outcomes[m]['detected_indices']]
            events.append((series,start,end,detected))
    cases=[]
    for label,predicate in [('all_detect',lambda n:n==3),('disagreement',lambda n:0<n<3),('all_miss',lambda n:n==0)]:
        candidate=next((e for e in events if predicate(len(e[3]))),None)
        if candidate:
            series,start,end,detected=candidate
            cases.append((label,series,start,end,', '.join(NAMES[m] for m in detected) or 'None'))
    if false_cases:
        series,stamp,method=false_cases[0]
        cases.append(('false_alert',series,stamp,stamp,f'False episode from {NAMES[method]}'))
    case_rows=[]
    for label,series,start,end,description in cases:
        low=start-np.timedelta64(120,'m');high=end+np.timedelta64(120,'m')
        fig,axes=plt.subplots(3,2,figsize=(11,7),sharex=True,layout='constrained')
        for j,method in enumerate(METHODS):
            rows,times,scores=cached[series,method];keep=(times>=low)&(times<=high)
            x=times[keep];observed=np.array([float(r['observed']) for r in rows])[keep]
            pred=np.array([float(r['prediction']) for r in rows])[keep]
            threshold=float(lookup[series,method]['threshold']);flags=scores[keep]>threshold
            # Break lines at gaps in eligible timestamps.
            gaps=np.r_[False,np.diff(x).astype('timedelta64[s]').astype(int)!=quality[series]]
            shown=observed.copy();shown[gaps]=np.nan
            shown_pred=pred.copy();shown_pred[gaps]=np.nan
            axes[j,0].plot(x,shown,label='Observed',lw=1)
            axes[j,0].plot(x,shown_pred,label='Rolling mean' if method=='rolling_12' else 'Forecast',lw=.8,alpha=.8)
            axes[j,0].scatter(x[flags],observed[flags],s=13,color='crimson',label='Alert',zorder=3)
            axes[j,0].set_ylabel(NAMES[method]+'\nMetric value',fontsize=9)
            axes[j,1].plot(x,scores[keep],lw=1,label='Score')
            axes[j,1].axhline(threshold,color='crimson',ls='--',lw=1,label='Threshold')
            axes[j,1].set_yscale('symlog',linthresh=max(abs(threshold)*.01,1e-9))
            axes[j,1].set_ylim(0,max(float(scores[keep].max()),threshold,1e-9)*1.25)
            axes[j,1].set_ylabel('Anomaly score\n(symlog)',fontsize=9)
            for ax in axes[j]:
                for r in annotations:
                    if r['series']==series:
                        a=np.datetime64(r['start']);b=np.datetime64(r['end'])
                        if a<=high and b>=low: ax.axvspan(a,b,color='orange',alpha=.15)
                ax.grid(alpha=.2);ax.xaxis.set_major_formatter(mdates.DateFormatter('%m-%d\n%H:%M'))
                ax.tick_params(labelsize=8)
        axes[0,0].legend(fontsize=7,loc='upper left');axes[0,1].legend(fontsize=7)
        fig.suptitle(f'{label.replace("_"," ").title()} | {series}\nDevelopment budget 0.5/day; shaded areas are annotation windows',fontsize=11)
        filename=f'case_{label}.png';fig.savefig(figures/filename,dpi=160);plt.close(fig)
        case_rows.append(dict(case=label,series=series,start=str(start),end=str(end),description=description,figure=filename))
    write_csv(out/'cases.csv',case_rows)
    manifest=json.loads((out/'run_manifest.json').read_text())
    lines=['# Initial development results','',
        'These results use development data for model/threshold selection and reporting. They are not held-out estimates. Test performance has not been evaluated.','',
        '| Method | Budget/day | Achieved mean false episodes/day | Macro detection | Windows detected |',
        '|---|---:|---:|---:|---:|']
    for r in summary:
        lines.append(f"| {NAMES[r['method']]} | {float(r['budget']):g} | {float(r['macro_false_episodes_per_day']):.3f} | {float(r['macro_detection_rate']):.1%} | {r['detected_windows']}/{r['total_windows']} |")
    matched=all(len({r['false_episodes_per_day'] for r in per if r['series']==series and float(r['budget'])==budget and r['method'] in METHODS})==1 for series in quality for budget in (.5,1.0))
    lines+=['','False-alert means include all 17 series; detection means include the 11 development series with complete windows. Rolling window 12 is the primary baseline; window 6 is a sensitivity check.',
        f'The three primary methods have identical achieved per-series false-alert rates at budgets 0.5 and 1/day in this run: {matched}. This is an observed development result, not a guarantee for future test data. The window-6 sensitivity has different achieved rates.',
        'At 0.1/day the budget permits zero false episodes on every development series. The tie-break then selects the fewest flagged readings, yielding no alerts. This is a conservative calibration-policy outcome, not evidence that every possible zero-false-alert threshold misses all anomalies.',
        '', '## Forecasts and computation','']
    paired=[]
    for series in quality:
        baseline=float(lookup[series,'persistence']['development_mae']);rf=float(lookup[series,'random_forest']['development_mae'])
        paired.append((baseline,rf))
    wins=sum(r<b for b,r in paired);ties=sum(r==b for b,r in paired)
    lines.append(f'Random Forest has lower development MAE than persistence on {wins}/17 series ({ties} ties). MAE values remain in per-series units in per_series.csv. The forest configuration was selected by development MAE, not detection rate.')
    candidates=read_csv(out/'forest_candidates.csv')
    lines.append(f"The run fitted {len(candidates)} forests (100 trees each, one worker). Total recorded forest fitting time: {sum(float(r['fit_seconds']) for r in candidates):.2f} seconds. Full experiment elapsed time: {manifest['elapsed_seconds']:.2f} seconds on {manifest['platform']}. These measurements describe this machine and run, not a deployment benchmark.")
    lines+=['','## Cases for qualitative review','',
        'Cases use the 0.5/day budget and are selected deterministically: the first series/window in filename/time order in each available outcome category, plus the first false episode. They illustrate behaviour, not its prevalence. Orange shading is an annotation window; red points are alerts. Lines break at gaps in scoring eligibility.','']
    for r in case_rows:
        lines.append(f"- **{r['case']} — {r['series']}**: {r['description']}. See figures/{r['figure']}.")
    lines += ['', 'The following observations were checked against the first run plots:',
        '- In ec2_cpu_utilization_53ea38, all methods flag the prominent spike near the end of the broad annotation window. Persistence also flags the return from the spike. This shows why episode counts and flagged-reading counts are different.',
        '- In ec2_cpu_utilization_5f5533, the rolling score stays below its selected threshold through the annotated window. Persistence and Random Forest cross their thresholds, but at different timestamps. Detection credit alone does not mean they identified the same change.',
        '- In ec2_cpu_utilization_fe7f93, large visible excursions inside the window still fail to cross the selected thresholds. A conspicuous change in the raw metric is not sufficient under these development-calibrated operating points. The rolling baseline also adapts its mean and spread during the excursion.',
        '- In ec2_cpu_utilization_24ae8d, a downward movement following nearly constant readings causes a rolling-threshold false episode; the forecast methods do not alert in that plotted interval. Low preceding variability can magnify a standardized deviation. False here means unmatched to the benchmark, not a confirmed harmless event.']
    lines+=['','## Interpretation limits','',
        'The development set contains 13 windows. Threshold calibration uses development annotations and the forest search uses development targets, making these selected results optimistic. Low false-alert budgets are coarse on short series. Timing is conditional on detection and should only be compared at similar achieved rates and on commonly detected windows; the summary timing fields alone do not establish which method is faster.',
        '', '## Remaining implementation','',
        'Review the plotted successes and failures, decide whether any development-only changes are justified, then freeze settings. Implement the separate final-test runner only after selection is complete. Produce the combined model-development and qualitative-analysis report from these tables and verified case interpretations.']
    (out/'development_results.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(f'Created tradeoff plot and {len(cases)} case plots')

if __name__=='__main__': main()
