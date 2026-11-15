"""Training-only estimators and causal baseline scores."""
import numpy as np
from sklearn.ensemble import RandomForestRegressor

FEATURES = ['lag_1','lag_2','lag_3','lag_6','lag_12','mean_6','std_6','mean_12','std_12']

def matrix(rows):
    return np.array([[float(row[k]) for k in FEATURES] for row in rows])

def targets(rows):
    return np.array([float(row['target']) for row in rows])

def rolling_score(train, development, window, floor_fraction):
    y = targets(train)
    # Relative floor from training only, with a numerical fallback for constants.
    floor = max(float(np.std(y))*floor_fraction,
                max(float(np.max(np.abs(y))),1.0)*1e-12)
    centre = np.array([float(r[f'mean_{window}']) for r in development])
    spread = np.array([float(r[f'std_{window}']) for r in development])
    return centre, np.abs(targets(development)-centre)/np.maximum(spread,floor),floor

def forest(train, development, config, depth, leaf):
    estimator = RandomForestRegressor(n_estimators=config['n_estimators'],
        max_depth=depth,min_samples_leaf=leaf,random_state=config['seed'],n_jobs=1,
        bootstrap=True,max_features=1.0,criterion='squared_error')
    estimator.fit(matrix(train),targets(train))
    return estimator
