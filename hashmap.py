class MyHashMap:
    MAX_LOAD_FACTOR = 0.75

    def __init__(self, capacity=8):
        self.capacity = capacity
        self.size = 0
        self.buckets = [[] for _ in range(capacity)]

    def _index(self, key):
        return hash(key) % self.capacity

    def load_factor(self):
        return self.size / self.capacity

    def _resize(self):
        old_buckets = self.buckets
        self.capacity *= 2
        self.buckets = [[] for _ in range(self.capacity)]
        for bucket in old_buckets:
            for key, value in bucket:
                self.buckets[self._index(key)].append((key, value))

    def put(self, key, value):
        bucket = self.buckets[self._index(key)]
        for i, (k, v) in enumerate(bucket):
            if k == key:
                bucket[i] = (key, value)
                return
        if (self.size + 1) / self.capacity > self.MAX_LOAD_FACTOR:
            self._resize()
        self.buckets[self._index(key)].append((key, value))
        self.size += 1

    def get(self, key):
        for k, v in self.buckets[self._index(key)]:
            if k == key:
                return v
        return None

    def contains(self, key):
        for k, v in self.buckets[self._index(key)]:
            if k == key:
                return True
        return False

    def remove(self, key):
        bucket = self.buckets[self._index(key)]
        for i, (k, v) in enumerate(bucket):
            if k == key:
                bucket.pop(i)
                self.size -= 1
                return True
        return False

    def __len__(self):
        return self.size

    def stats(self):
        print('size:', self.size)
        print('capacity:', self.capacity)
        print('load_factor:', self.load_factor())
        print('Пустых buckets:', sum(not bucket for bucket in self.buckets))
        print('Самый длинный bucket:', max(len(bucket) for bucket in self.buckets))
