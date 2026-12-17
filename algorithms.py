from threading import RLock
from time import perf_counter
import random

from hashmap import MyHashMap
from segment_tree import SegmentTree


def linear_search(values, target):
    for row_id, key in enumerate(values):
        if key == target:
            return row_id
    return None


def build_hash_index(values):
    index = MyHashMap()
    for row_id, key in enumerate(values):
        index.put(key, row_id)
    return index


class FlightAlgorithms:
    def __init__(self, df):
        self.df = df
        self.keys = df['Flight_ID'].tolist()
        if df['Flight_ID'].isna().any() or not df['Flight_ID'].is_unique:
            raise ValueError('Flight_ID должен быть уникальным и без пропусков.')
        start = perf_counter()
        self.index = build_hash_index(self.keys)
        self.hash_build_ms = (perf_counter() - start) * 1000
        self.durations = df['Flight_Duration_Min'].astype(int).tolist()
        start = perf_counter()
        self.segment = SegmentTree(self.durations)
        self.segment_build_ms = (perf_counter() - start) * 1000
        self.lock = RLock()

    def find(self, flight_id):
        row_id = self.index.get(flight_id.strip().upper())
        if row_id is None:
            return None
        with self.lock:
            result = self.df.iloc[row_id].to_dict()
            result['position'] = row_id + 1
            result['simulation_duration'] = self.segment.a[row_id]
        return result

    def hash_benchmark(self):
        n = len(self.keys)
        ids = [self.keys[round(i * (n - 1) / 29)] for i in range(30)]
        start = perf_counter()
        linear = [linear_search(self.keys, key) for key in ids]
        linear_ms = (perf_counter() - start) * 1000
        start = perf_counter()
        hashed = [self.index.get(key) for key in ids]
        hash_ms = (perf_counter() - start) * 1000
        assert linear == hashed
        return dict(n=n, requests=len(ids), linear_ms=linear_ms, hash_ms=hash_ms,
                    build_ms=self.hash_build_ms, capacity=self.index.capacity,
                    load=self.index.load_factor(), longest=max(map(len, self.index.buckets)))

    def range_query(self, left, right):
        if not 1 <= left <= right <= len(self.keys):
            raise ValueError(f'Диапазон должен быть от 1 до {len(self.keys)} включительно.')
        with self.lock:
            start = perf_counter()
            total = self.segment.query(left - 1, right - 1)
            tree_ms = (perf_counter() - start) * 1000
            return dict(left=left, right=right, first=self.keys[left-1],
                        last=self.keys[right-1], count=right-left+1,
                        total=total, average=total/(right-left+1), ms=tree_ms)

    def update(self, flight_id, new_duration):
        row = self.index.get(flight_id.strip().upper())
        if row is None:
            raise ValueError('Рейс не найден.')
        if not 1 <= new_duration <= 10000:
            raise ValueError('Длительность должна быть от 1 до 10000 минут.')
        with self.lock:
            old = self.segment.a[row]
            self.segment.update(row, new_duration)
        return dict(flight_id=self.keys[row], position=row+1, old=old, new=new_duration)

    def reset(self):
        with self.lock:
            self.segment = SegmentTree(self.durations)

    def segment_benchmark(self, operations=1000):
        # Одинаковая нагрузка на копиях, не изменяем данные веб-сессии.
        source = self.durations
        n = len(source)
        rng = random.Random(42)
        tasks = []
        for i in range(operations):
            if i % 2 == 0:
                tasks.append(('update', rng.randrange(n), rng.randint(60, 900)))
            else:
                l, r = sorted((rng.randrange(n), rng.randrange(n)))
                tasks.append(('query', l, r))
        naive = source.copy()
        start = perf_counter()
        tree = SegmentTree(source)
        build_ms = (perf_counter() - start) * 1000
        expected = []
        start = perf_counter()
        for kind, l, r in tasks:
            if kind == 'update':
                naive[l] = r
            else:
                expected.append(sum(naive[l:r+1]))
        naive_ms = (perf_counter() - start) * 1000
        actual = []
        start = perf_counter()
        for kind, l, r in tasks:
            if kind == 'update':
                tree.update(l, r)
            else:
                actual.append(tree.query(l, r))
        tree_ms = (perf_counter() - start) * 1000
        assert actual == expected
        return dict(n=n, operations=operations, updates=(operations+1)//2,
                    queries=operations//2, build_ms=build_ms, naive_ms=naive_ms,
                    tree_ms=tree_ms)
