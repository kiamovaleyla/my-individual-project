import math
from time import perf_counter

import numpy as np


def check_1(x, data):
    return np.count_nonzero(data <= x) >= math.ceil(0.50 * len(data))


def solve_1(data):
    left, right = math.floor(data.min()), math.ceil(data.max())
    while left < right:
        mid = (left + right) // 2
        if check_1(mid, data):
            right = mid
        else:
            left = mid + 1
    return left


def check_2(x, data):
    return np.count_nonzero(data > x) >= math.ceil(0.10 * len(data))


def check_3(x, data):
    return data[data >= x].sum() >= 0.25 * data.sum()


def last_true(data, check, left, right):
    while right - left > 1:
        mid = (left + right) // 2
        if check(mid, data):
            left = mid
        else:
            right = mid
    return left


def solve_2(data):
    return last_true(data, check_2, math.floor(data.min()) - 1, math.ceil(data.max()))


def solve_3(data):
    return last_true(data, check_3, math.floor(data.min()) - 1, math.floor(data.max()) + 1)


def analyze_thresholds(df):
    cases = [
        ('Минимальный порог прибытия (≥ 50% рейсов не позже X)',
         'Arrival_Delay_Min', 'мин', solve_1, check_1, True),
        ('Максимальный порог отправления (≥ 10% задержек строго больше X)',
         'Departure_Delay_Min', 'мин', solve_2, check_2, False),
        ('Максимальное расстояние (≥ 25% суммарного километража)',
         'Flight_Distance_KM', 'км', solve_3, check_3, False),
    ]
    results = []
    for title, column, unit, solve, check, first in cases:
        data = df[column].dropna().to_numpy(dtype=float)
        data = data[np.isfinite(data)]
        if not len(data):
            continue
        if solve is solve_3:
            data = data[data >= 0]
            if not len(data) or data.sum() <= 0:
                continue
        start = perf_counter()
        answer = solve(data)
        elapsed = (perf_counter() - start) * 1000
        neighbor = answer - 1 if first else answer + 1
        passed = bool(check(answer, data))
        neighbor_passed = bool(check(neighbor, data))
        results.append(dict(title=title, column=column, answer=answer, unit=unit,
                            n=len(data), neighbor=neighbor, passed=passed,
                            neighbor_passed=neighbor_passed, ms=elapsed))
    return results
