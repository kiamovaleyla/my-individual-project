from collections import defaultdict
from time import perf_counter
import random

PRIME = 1_000_003


def jaccard(a, b):
    return len(a & b) / len(a | b) if a | b else 1.0


def generate_hash_params(num_perm=128, seed=42):
    rng = random.Random(seed)
    seen = set()
    result = []
    while len(result) < num_perm:
        pair = rng.randrange(1, PRIME), rng.randrange(PRIME)
        if pair not in seen:
            result.append(pair)
            seen.add(pair)
    return result


def signature(items, params, item_to_id):
    ids = [item_to_id[item] for item in items]
    return tuple(min((a * item + b) % PRIME for item in ids) for a, b in params)


def estimate_minhash(a, b):
    return sum(x == y for x, y in zip(a, b)) / len(a)


def bands_of(sig, width):
    if width <= 0 or len(sig) % width:
        raise ValueError('Ширина полосы должна делить длину подписи.')
    return [tuple(sig[i:i + width]) for i in range(0, len(sig), width)]


def build_index(signatures, width):
    index = defaultdict(set)
    for name, sig in signatures.items():
        for number, band in enumerate(bands_of(sig, width)):
            index[(number, band)].add(name)
    return index


def find_candidates(name, signatures, index, width):
    if name not in signatures:
        return set()
    candidates = set()
    for number, band in enumerate(bands_of(signatures[name], width)):
        candidates.update(index.get((number, band), ()))
    candidates.discard(name)
    return candidates


def make_profiles(df, mode):
    if mode == 'airline':
        pairs = df[['Airline', 'Destination_Airport']].dropna().drop_duplicates()
        profiles = pairs.groupby('Airline')['Destination_Airport'].agg(set).to_dict()
    elif mode == 'number':
        pairs = df[['Flight_Number', 'Origin_Airport', 'Destination_Airport']].dropna().drop_duplicates().copy()
        pairs['route'] = pairs['Origin_Airport'] + ' → ' + pairs['Destination_Airport']
        profiles = pairs.groupby('Flight_Number')['route'].agg(set).to_dict()
    else:
        raise ValueError('Неизвестный тип профиля.')
    return {str(name): items for name, items in profiles.items() if len(items) >= 2}


class FlightLSHIndex:
    def __init__(self, profiles, num_perm=128, width=4):
        if num_perm not in (16, 64, 128, 256) or width not in (2, 4, 8, 16):
            raise ValueError('Недопустимые параметры подписи.')
        self.profiles = profiles
        self.num_perm, self.width = num_perm, width
        params = generate_hash_params(num_perm)
        universe = sorted(set().union(*profiles.values())) if profiles else []
        item_to_id = {item: i for i, item in enumerate(universe, 1)}
        if len(item_to_id) >= PRIME:
            raise ValueError('Слишком много разных маршрутов.')
        start = perf_counter()
        # MinHash каждого возможного элемента вычисляем один раз.
        hashes = {item: [(a * i + b) % PRIME for a, b in params]
                  for item, i in item_to_id.items()}
        self.signatures = {
            name: tuple(min(values) for values in zip(*(hashes[item] for item in items)))
            for name, items in profiles.items()
        }
        self.signatures_ms = (perf_counter() - start) * 1000
        start = perf_counter()
        self.index = build_index(self.signatures, width)
        self.index_ms = (perf_counter() - start) * 1000

    def similar(self, name, top=10, threshold=0.5):
        if name not in self.signatures:
            raise ValueError('Профиль не найден: проверьте имя/номер или число маршрутов (нужно ≥ 2).')
        start = perf_counter()
        candidates = find_candidates(name, self.signatures, self.index, self.width)
        items = self.profiles[name]
        rows = [dict(name=other, exact=jaccard(items, self.profiles[other]),
                     estimated=estimate_minhash(self.signatures[name], self.signatures[other]),
                     items=len(self.profiles[other]))
                for other in candidates]
        rows.sort(key=lambda row: (-row['exact'], row['name']))
        query_ms = (perf_counter() - start) * 1000
        # Точный проход — только для учебной оценки recall (не часть LSH-запроса).
        true_matches = {other for other, profile in self.profiles.items()
                        if other != name and jaccard(items, profile) >= threshold}
        recall = len(candidates & true_matches) / len(true_matches) if true_matches else None
        return dict(name=name, candidates=len(candidates), profiles=len(self.profiles),
                    items=len(items), true_matches=len(true_matches), recall=recall,
                    threshold=threshold, rows=rows[:top], query_ms=query_ms,
                    signatures_ms=self.signatures_ms, index_ms=self.index_ms,
                    num_perm=self.num_perm, width=self.width)
