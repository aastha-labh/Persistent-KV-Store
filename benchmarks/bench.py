"""Throughput benchmark: operations per second with and without durability."""
import json
import os
import platform
import random
import statistics
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from pykv.store import Store

KEYSPACE = 10_000          # number of different keys used
REPEATS = 3                # each measurement is repeated; we report the median
VALUE = "x" * 32

MODES = {
    "memory only":     {"wal": False, "fsync": False, "ops": 200_000},
    "WAL, flush only": {"wal": True,  "fsync": False, "ops": 50_000},
    "WAL, fsync":      {"wal": True,  "fsync": True,  "ops": 2_000},
}
WORKLOADS = ["SET", "GET", "MIXED 80/20"]


def run_once(mode, workload):
    cfg = MODES[mode]
    n = cfg["ops"]
    with tempfile.TemporaryDirectory() as folder:
        wal_path = os.path.join(folder, "bench.log") if cfg["wal"] else None
        store = Store(capacity=100_000, wal_path=wal_path, fsync=cfg["fsync"])

        for i in range(KEYSPACE):                    # prefill: bypass the log on purpose
            store.cache.put(f"key{i}", VALUE)

        rng = random.Random(1)                       # fixed seed: same pattern every run
        keys = [f"key{rng.randrange(KEYSPACE)}" for _ in range(n)]
        if workload == "SET":
            is_write = [True] * n
        elif workload == "GET":
            is_write = [False] * n
        else:
            is_write = [rng.random() < 0.2 for _ in range(n)]

        start = time.perf_counter()
        for key, write in zip(keys, is_write):
            if write:
                store.set(key, VALUE)
            else:
                store.get(key)
        elapsed = time.perf_counter() - start

        store.close()                                # close before the folder is deleted
    return n / elapsed


def main():
    results = {}
    print(f"{'mode':<18}{'workload':<14}{'ops/sec':>12}")
    print("-" * 44)
    for mode in MODES:
        results[mode] = {}
        for workload in WORKLOADS:
            runs = [run_once(mode, workload) for _ in range(REPEATS)]
            median = statistics.median(runs)
            results[mode][workload] = round(median)
            print(f"{mode:<18}{workload:<14}{round(median):>12,}")
        print()

    output = {
        "machine": {
            "platform": platform.platform(),
            "processor": platform.processor(),
            "cpu_count": os.cpu_count(),
            "python": platform.python_version(),
        },
        "settings": {
            "keyspace": KEYSPACE,
            "repeats": REPEATS,
            "operations_per_run": {m: c["ops"] for m, c in MODES.items()},
        },
        "ops_per_second": results,
    }
    path = os.path.join(ROOT, "benchmarks", "results.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2)
    print("saved ->", path)


if __name__ == "__main__":
    main()