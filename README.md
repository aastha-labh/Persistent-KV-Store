# Persistent-KV-Store: a persistent key-value store in Python

A small Redis-like database written from scratch in Python (standard library only, plus `pytest` and `matplotlib` for tests and charts).

- **LRU cache built by hand**: hash map + doubly linked list, O(1) `get` / `put` / `delete` / eviction (no `OrderedDict`, no `functools.lru_cache`)
- **TTL expiry**: lazy expiry on access plus a background active-expiry thread
- **Durability**: every write is appended to a write-ahead log (WAL) before memory changes; the state is rebuilt from the log on restart
- **Log compaction**: snapshot written to a temp file and swapped in atomically, so the log never grows forever
- **TCP server**: thread per client, text protocol (`SET`, `GET`, `DEL`, `EXPIRE`, `TTL`) and a small client
- **Tested**: 70 pytest tests, including a crash-recovery test that kills the server process and verifies the data after restart

## Architecture

```
                 ┌──────────────┐     text lines over TCP
                 │   Client     │ ─────────────────────────┐
                 └──────────────┘                          │
                                                           ▼
  ┌────────────────────────────── KVServer (server.py) ───────────────────────────┐
  │  accept loop ──► one thread per client ──► global lock ──► commands.execute() │
  │  purge thread (every 1s, same lock) ──────────────────────► store.purge()     │
  └──────────────────────────────────────────────┬─────────────────────────────────┘
                                                 ▼
  ┌──────────────────────────────── Store (store.py) ─────────────────────────────┐
  │                                                                               │
  │   LRUCache (lru_cache.py)                  expires: key -> deadline           │
  │   ┌───────────────┐   ┌──────────────────────────────────────────┐            │
  │   │ hash map      │──►│ HEAD ◄─► [newest] ◄─► ... ◄─► [oldest] ◄─► TAIL │     │
  │   │ key -> node   │   └──────────────────────────────────────────┘            │
  │   └───────────────┘     doubly linked list = order of use                     │
  │                                                                               │
  │   1. append record to the WAL ───────────┐   (write-ahead: log FIRST)         │
  │   2. then update memory                  │                                    │
  └──────────────────────────────────────────┼────────────────────────────────────┘
                                             ▼
  ┌──────────────────────────── WAL (wal.py) ───────────────────────────────────┐
  │  wal.log: one JSON record per line, append-only                              │
  │  {"op":"SET","key":"a","value":"1"}                                          │
  │  {"op":"EXPIRE","key":"a","deadline":1797691085.5}   (absolute time)         │
  │  {"op":"DEL","key":"a"}                                                      │
  │                                                                              │
  │  restart:  read log ─► replay into memory ─► trim to capacity ─► drop expired│
  │  compact:  write wal.log.tmp ─► fsync ─► os.replace (atomic swap)            │
  └──────────────────────────────────────────────────────────────────────────────┘
```

## Quick start

```bash
git clone https://github.com/aastha-labh/Persistent-KV-Store
cd Persistent-KV-Store
python -m venv .venv
.venv\Scripts\activate          # Windows;  Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt

python -m pykv.server --wal data.log        # terminal 1
python -m pykv.client                       # terminal 2
```

```
pykv> SET city Warangal
OK
pykv> EXPIRE city 3600
OK
pykv> GET city
VALUE Warangal
pykv> TTL city
TTL 3599
```

Stop the server (Ctrl+C), start it again with the same `--wal` file, and the data is still there.

Server options: `--port`, `--wal`, `--capacity` (max keys, LRU eviction), `--no-fsync`, `--compact-threshold`.

## Protocol

One command per line, ending in `\n`. Keys cannot contain spaces; values can.

| Request | Reply |
|---|---|
| `SET key value` | `OK` |
| `GET key` | `VALUE <value>` or `NOT_FOUND` |
| `DEL key` | `OK` or `NOT_FOUND` |
| `EXPIRE key seconds` | `OK` or `NOT_FOUND` |
| `TTL key` | `TTL <seconds>` (`-1` = no TTL, `-2` = no such key) |

Errors start with `ERR`.

## Design decisions

- **Write-ahead logging**: the log record is written (and flushed) before memory is changed and before the client hears `OK`, so anything acknowledged can be rebuilt after a crash.
- **Torn writes**: a half-written last line (crash mid-write) is ignored on read and cut off before new records are appended; corruption in the middle of the log raises an error.
- **TTL as absolute deadlines** (`time.time()`), so a deadline stored in the log still means the same instant after a restart. Expiry is lazy (checked on access) plus an active background purge.
- **Eviction is logged as a delete**, otherwise replay would bring evicted keys back.
- **LRU order is not persisted.** Replay rebuilds all keys, then trims to capacity from the least-recent end (same trade-off as Redis).
- **Atomic compaction**: the snapshot goes to a temp file, is fsynced, then swapped in with `os.replace`; a leftover temp file after a crash is deleted on startup.
- **Concurrency**: one global lock around every command (and the purge thread). Simple and correct; only one command runs at a time.

## Benchmarks

In-process throughput (no network), median of 3 runs, 10,000 keys, 32-byte values. 
Hardware: 'platform': 'Windows-11-10.0.26200-SP0', 'processor': 'Intel64 Family 6 Model 186 Stepping 2, GenuineIntel', 'cpu_count': 12, 'python': '3.14.2'.

| Mode | SET | GET | MIXED 80% read / 20% write |
|---|---:|---:|---:|
| Memory only (no log) | 1,078,877 | 1,439,205 | 1,679,186 |
| WAL, flush only | 68,045 | 1,746,908 | 235,443 |
| WAL, fsync every write | 615 | 1,718,213 | 3,193 |

![Benchmark chart](benchmarks/benchmark.png)

Writing to the log cost about 16x in write throughput, and forcing every write to the physical disk (`fsync`) about another 111x. Reads do not touch the log, so `GET` is unaffected; the small differences between the GET rows are run-to-run noise. Reproduce with `python benchmarks/bench.py` then `python benchmarks/plot.py`.

## Tests

```bash
pytest -v
python scripts/crash_test.py
```

`scripts/crash_test.py` starts the server as a separate process, writes data over TCP, kills the process abruptly (`kill`, so no shutdown code runs), appends a half-written line to the log, restarts, and verifies every key, deletion and TTL, repeated over 3 kills.

## Limitations

- The crash test kills the process; it does not simulate a power failure or a disk that lies about `fsync`.
- One global lock and a thread per client: fine for this scale, not for thousands of clients.
- Values are strings; there are no authentication, replication or transactions.
- Active expiry scans every key that has a TTL, which can cause latency spikes with millions of TTL keys.

## Possible improvements

- Sampled or heap-based expiry instead of a full scan
- Event-loop (`selectors` / `asyncio`) server instead of a thread per client
- Group commit (batch several writes per `fsync`) to raise durable write throughput
- Checksums on log records to detect corruption in the middle of the file
