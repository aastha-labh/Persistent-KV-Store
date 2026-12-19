import json
import os
import time
from pykv.lru_cache import LRUCache
from pykv.wal import WAL


class Store:
    """In-memory key-value store: LRU cache + TTL expiry + write-ahead log."""

    def __init__(self, capacity=1000, clock=time.time, wal_path=None, fsync=True,
                 compact_threshold=None):
        self.cache = LRUCache(capacity)
        self.expires = {}                 # key -> deadline
        self.clock = clock
        self.wal = None
        self.wal_path = wal_path
        self.fsync = fsync
        self.compact_threshold = compact_threshold
        self.wal_records = 0              # lines currently in the log file
        self.base_records = 0             # lines right after the last compaction
        if wal_path is not None:
            tmp = wal_path + ".tmp"
            if os.path.exists(tmp):
                os.remove(tmp)            # junk left by a crash during compaction
            records = WAL.read_all(wal_path)
            self._replay(records)
            self.wal_records = len(records)
            self.wal = WAL(wal_path, fsync=fsync)

    # ---------- durability ----------
    def _log(self, record):
        if self.wal is not None:
            self.wal.append(record)
            self.wal_records += 1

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

    def compact(self):
        """Rewrite the log so it holds only the current state. Returns lines written."""
        if self.wal is None:
            return 0
        self.purge_expired()
        tmp = self.wal_path + ".tmp"
        count = 0
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            for key, value in self.cache.items_oldest_first():     # oldest first!
                f.write(json.dumps({"op": "SET", "key": key, "value": value}) + "\n")
                count += 1
                if key in self.expires:
                    f.write(json.dumps({"op": "EXPIRE", "key": key,
                                        "deadline": self.expires[key]}) + "\n")
                    count += 1
            f.flush()
            os.fsync(f.fileno())                    # snapshot is safely on disk
        self.wal.close()                            # Windows: close before replacing
        os.replace(tmp, self.wal_path)              # the atomic swap
        self.wal = WAL(self.wal_path, fsync=self.fsync)
        self.wal_records = count
        self.base_records = count
        return count

    def _maybe_compact(self):
        if self.compact_threshold is None or self.wal is None:
            return
        if self.wal_records >= max(self.compact_threshold, 2 * self.base_records):
            self.compact()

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
        self._maybe_compact() 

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
        self._maybe_compact() 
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
        self._maybe_compact() 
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