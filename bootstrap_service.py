from time import perf_counter
import numpy as np


def bootstrap(values, repeats=1000, statistic=np.mean, seed=42):
    rng = np.random.default_rng(seed)
    results = []
    for _ in range(repeats):
        sample = rng.choice(values, size=len(values), replace=True)
        results.append(statistic(sample))
    return np.array(results)


def bootstrap_ci(values, repeats=1000, stat_name='mean', seed=42):
    values = np.asarray(values, dtype=float)
    values = values[np.isfinite(values)]
    if len(values) < 2:
        raise ValueError('Нужно минимум 2 рейса с известной длительностью.')
    if not 100 <= repeats <= 2000:
        raise ValueError('Допустимо от 100 до 2000 повторов.')
    if stat_name not in ('mean', 'median'):
        raise ValueError('Выберите среднее или медиану.')
    statistic = np.mean if stat_name == 'mean' else np.median
    start = perf_counter()
    boot = bootstrap(values, repeats, statistic, seed)
    low, high = np.percentile(boot, [2.5, 97.5])
    elapsed = (perf_counter() - start) * 1000
    counts, edges = np.histogram(boot, bins=24)
    return dict(n=len(values), repeats=repeats, statistic=stat_name,
                observed=float(statistic(values)), low=float(low), high=float(high),
                ms=elapsed, histogram=[dict(left=float(edges[i]), right=float(edges[i+1]),
                                           count=int(count)) for i, count in enumerate(counts)],
                max_count=int(counts.max()))
