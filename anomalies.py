from time import perf_counter
import numpy as np
from sklearn.ensemble import IsolationForest

FEATURES = ['Flight_Distance_KM', 'Flight_Duration_Min', 'Fuel_Consumption']


def iqr_mask(values):
    q1, q3 = values.quantile(0.25), values.quantile(0.75)
    iqr = q3 - q1
    return (values < q1 - 1.5 * iqr) | (values > q3 + 1.5 * iqr)


def prepare_data(df):
    data = df.drop_duplicates().copy()
    data = data.loc[data['Cancellation_Flag'].ne(1)].copy()
    valid = np.isfinite(data[FEATURES]).all(axis=1) & (data[FEATURES] > 0).all(axis=1)
    return data.loc[valid].copy()


def detect_anomalies(df, n_estimators=100, max_samples=256, contamination=0.01, top=10):
    if n_estimators not in (25, 100, 200) or max_samples not in (64, 256, 512):
        raise ValueError('Недопустимые параметры Isolation Forest.')
    if contamination not in (0.01, 0.05):
        raise ValueError('Доля аномалий: 1% или 5%.')
    data = prepare_data(df)
    if len(data) < 2:
        raise ValueError('Для Isolation Forest нужно минимум 2 подходящих рейса.')
    X = data[FEATURES]
    flags = X.apply(iqr_mask)
    data['iqr_flag'] = flags.any(axis=1)
    model = IsolationForest(n_estimators=n_estimators, max_samples=min(max_samples, len(data)),
                            contamination=contamination, random_state=42, n_jobs=1)
    start = perf_counter()
    model.fit(X)
    fit_ms = (perf_counter() - start) * 1000
    start = perf_counter()
    # decision_function = score_samples - offset_; оценки используем один раз.
    data['anomaly_score'] = -model.score_samples(X)
    data['label'] = np.where(data['anomaly_score'] > -model.offset_, -1, 1)
    score_ms = (perf_counter() - start) * 1000
    cols = ['Flight_ID', 'Aircraft_Type', *FEATURES, 'iqr_flag', 'anomaly_score', 'label']
    rows = data.nlargest(top, 'anomaly_score')[cols].to_dict('records')
    return dict(n=len(data), excluded=len(df)-len(data), iqr=int(data['iqr_flag'].sum()),
                anomalies=int((data['label'] == -1).sum()),
                both=int((data['iqr_flag'] & (data['label'] == -1)).sum()),
                rows=rows, fit_ms=fit_ms, score_ms=score_ms, trees=n_estimators,
                samples=model.max_samples_, contamination=contamination,
                feature_iqr={name: int(flags[name].sum()) for name in FEATURES},
                medians=X.median().to_dict(), threshold=float(-model.offset_))
