import time
from pykv.lru_cache import LRUCache


class Store:
    """In-memory key-value store: LRU cache + TTL expiry."""

    def __init__(self, capacity=1000, clock=time.time):
        self.cache = LRUCache(capacity)   # key -> value, with LRU eviction
        self.expires = {}                 # key -> deadline (only keys that have a TTL)
        self.clock = clock                # injected so tests can fake time

    def _expire_if_needed(self, key):
        """Lazy expiry. Returns True if the key was expired (and removed) just now."""
        deadline = self.expires.get(key)
        if deadline is not None and deadline <= self.clock():
            self.cache.delete(key)
            del self.expires[key]
            return True
        return False

    def set(self, key, value):
        evicted = self.cache.put(key, value)
        if evicted is not None:
            self.expires.pop(evicted, None)   # evicted key must lose its TTL entry too
        self.expires.pop(key, None)           # SET clears any old TTL

    def get(self, key):
        if self._expire_if_needed(key):
            return None
        return self.cache.get(key)

    def delete(self, key):
        self._expire_if_needed(key)           # an expired key counts as already gone
        existed = self.cache.delete(key)
        self.expires.pop(key, None)
        return existed

    def expire(self, key, seconds):
        """Give an existing key a TTL. Returns True if the key existed."""
        if self._expire_if_needed(key):
            return False
        if key not in self.cache.map:
            return False
        if seconds <= 0:
            self.delete(key)
            return True
        self.expires[key] = self.clock() + seconds   # store the DEADLINE
        return True

    def ttl(self, key):
        """Seconds left. -1 = no TTL, -2 = key does not exist (same as Redis)."""
        if self._expire_if_needed(key) or key not in self.cache.map:
            return -2
        deadline = self.expires.get(key)
        if deadline is None:
            return -1
        return deadline - self.clock()

    def purge_expired(self):
        """Active expiry: remove every expired key. Returns how many were removed."""
        now = self.clock()
        dead = [key for key, deadline in self.expires.items() if deadline <= now]
        for key in dead:
            self.cache.delete(key)
            del self.expires[key]
        return len(dead)

    def __len__(self):
        return len(self.cache)    # may include expired keys nobody has touched yet