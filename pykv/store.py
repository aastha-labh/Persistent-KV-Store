import time
from pykv.lru_cache import LRUCache
from pykv.wal import WAL


class Store:
    """In-memory key-value store: LRU cache + TTL expiry + write-ahead log."""

    def __init__(self, capacity=1000, clock=time.time, wal_path=None, fsync=True):
        self.cache = LRUCache(capacity)
        self.expires = {}                 # key -> deadline
        self.clock = clock
        self.wal = None
        if wal_path is not None:
            self._replay(WAL.read_all(wal_path))        # 1. rebuild RAM from the old log
            self.wal = WAL(wal_path, fsync=fsync)       # 2. then open it for new writes

    # ---------- durability ----------
    def _log(self, record):
        if self.wal is not None:
            self.wal.append(record)

    def _replay(self, records):
        """Rebuild state from log records. Writes NOTHING to the log."""
        real_capacity = self.cache.capacity
        self.cache.capacity = float("inf")        # no eviction while replaying
        for r in records:
            key = r["key"]
            if r["op"] == "SET":
                self.cache.put(key, r["value"])
                self.expires.pop(key, None)
            elif r["op"] == "DEL":
                self.cache.delete(key)
                self.expires.pop(key, None)
            elif r["op"] == "EXPIRE":
                if key in self.cache.map:
                    self.expires[key] = r["deadline"]
        self.cache.capacity = real_capacity
        while len(self.cache) > real_capacity:    # trim from the least-recent end
            self.expires.pop(self.cache.pop_lru(), None)
        self.purge_expired()

    def close(self):
        if self.wal is not None:
            self.wal.close()

    # ---------- expiry ----------
    def _expire_if_needed(self, key):
        """Lazy expiry. Returns True if the key was expired (and removed) just now."""
        deadline = self.expires.get(key)
        if deadline is not None and deadline <= self.clock():
            self.cache.delete(key)
            del self.expires[key]
            return True
        return False

    def purge_expired(self):
        """Active expiry: remove every expired key. Returns how many were removed."""
        now = self.clock()
        dead = [key for key, deadline in self.expires.items() if deadline <= now]
        for key in dead:
            self.cache.delete(key)
            del self.expires[key]
        return len(dead)

    # ---------- commands ----------
    def set(self, key, value):
        self._log({"op": "SET", "key": key, "value": value})     # log FIRST
        evicted = self.cache.put(key, value)
        self.expires.pop(key, None)                              # SET clears old TTL
        if evicted is not None:
            self.expires.pop(evicted, None)
            self._log({"op": "DEL", "key": evicted})             # eviction is a delete

    def get(self, key):
        if self._expire_if_needed(key):
            return None
        return self.cache.get(key)

    def delete(self, key):
        self._expire_if_needed(key)
        if key not in self.cache.map:
            return False
        self._log({"op": "DEL", "key": key})                     # log FIRST
        self.cache.delete(key)
        self.expires.pop(key, None)
        return True

    def expire(self, key, seconds):
        """Give an existing key a TTL. Returns True if the key existed."""
        if self._expire_if_needed(key):
            return False
        if key not in self.cache.map:
            return False
        if seconds <= 0:
            self.delete(key)
            return True
        deadline = self.clock() + seconds
        self._log({"op": "EXPIRE", "key": key, "deadline": deadline})   # absolute time!
        self.expires[key] = deadline
        return True

    def ttl(self, key):
        """Seconds left. -1 = no TTL, -2 = key does not exist (same as Redis)."""
        if self._expire_if_needed(key) or key not in self.cache.map:
            return -2
        deadline = self.expires.get(key)
        if deadline is None:
            return -1
        return deadline - self.clock()

    def __len__(self):
        return len(self.cache)