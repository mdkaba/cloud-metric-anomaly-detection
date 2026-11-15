"""Shared episode scoring. An episode matches only by its first alert."""
import numpy as np

def evaluate(timestamps, scores, threshold, cadence, windows):
    times = np.asarray(timestamps, dtype='datetime64[s]')
    scores = np.asarray(scores, dtype=float)
    if not len(times) or len(times) != len(scores):
        raise ValueError('Require nonempty aligned timestamps and scores')
    if not np.isfinite(scores).all() or not np.isfinite(threshold):
        raise ValueError('Scores and threshold must be finite')
    if cadence <= 0 or (np.diff(times).astype('timedelta64[s]').astype(int) <= 0).any():
        raise ValueError('Require positive cadence and strictly increasing times')
    alerts = scores > threshold
    connected = np.r_[False, np.diff(times).astype('timedelta64[s]').astype(int) == cadence]
    starts = np.flatnonzero(alerts & ~(np.r_[False, alerts[:-1]] & connected))
    ends = np.flatnonzero(alerts & ~(np.r_[alerts[1:], False] & np.r_[connected[1:], False]))
    detected, episodes, timing = set(), [], []
    false = duplicates = 0
    for first, last in zip(starts, ends):
        match = next((i for i,(start,end) in enumerate(windows) if start <= times[first] <= end), None)
        kind = 'false'
        if match is None:
            false += 1
        elif match in detected:
            duplicates += 1
            kind = 'duplicate'
        else:
            detected.add(match)
            kind = 'detection'
            timing.append(float((times[first]-windows[match][0])/np.timedelta64(1,'m')))
        episodes.append(dict(start=str(times[first]),end=str(times[last]),kind=kind,window_index=match))
    days = len(times)*cadence/86400
    return dict(eligible_readings=len(times), exposure_days=days,
                false_episodes=false, false_episodes_per_day=false/days,
                detected_windows=len(detected), total_windows=len(windows),
                detection_rate=len(detected)/len(windows) if windows else None,
                duplicate_episodes=duplicates, alert_readings=int(alerts.sum()),
                alert_fraction=float(alerts.mean()),
                mean_detection_minutes=float(np.mean(timing)) if timing else None,
                detected_indices=sorted(detected), episodes=episodes)

def calibrate(timestamps, scores, cadence, windows, budget, minimum_quantile=0.9):
    """Enumerate thresholds: episode counts are not monotonic in threshold."""
    scores = np.asarray(scores,dtype=float)
    lower = np.quantile(scores,minimum_quantile)
    candidates = np.unique(scores[scores >= lower])
    best = None
    for threshold in candidates:
        result = evaluate(timestamps,scores,float(threshold),cadence,windows)
        if result['false_episodes_per_day'] > budget + 1e-12:
            continue
        if windows:
            key = (-result['detected_windows'], result['false_episodes'],
                   result['alert_readings'], -float(threshold))
        else:
            # No events to optimize: retain false-alarm calibration near the budget.
            key = (-result['false_episodes_per_day'],result['alert_readings'],-float(threshold))
        if best is None or key < best[0]:
            best = (key,float(threshold),result)
    if best is None:
        raise RuntimeError('Maximum-score threshold must yield no alerts')
    return best[1],best[2]
