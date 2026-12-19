import os
from pykv.store import Store
from pykv.wal import WAL


def open_store(path, now, capacity=10, threshold=None):
    return Store(capacity=capacity, clock=lambda: now[0], wal_path=path,
                 compact_threshold=threshold)


def test_compaction_shrinks_log_and_keeps_state(tmp_path):
    path = str(tmp_path / "wal.log")
    now = [1000.0]
    s = open_store(path, now)
    for i in range(100):
        s.set("a", str(i))
    s.set("b", "x")
    s.delete("b")
    assert len(WAL.read_all(path)) == 102
    assert s.compact() == 1
    assert len(WAL.read_all(path)) == 1
    s.close()
    s2 = open_store(path, now)
    assert s2.get("a") == "99"
    assert s2.get("b") is None
    s2.close()


def test_compaction_preserves_lru_order(tmp_path):
    path = str(tmp_path / "wal.log")
    now = [1000.0]
    s = open_store(path, now, capacity=3)
    s.set("a", "1")
    s.set("b", "2")
    s.set("c", "3")
    s.get("a")                         # order is now: a c b  (b is the oldest)
    s.compact()
    s.close()
    s2 = open_store(path, now, capacity=3)
    s2.set("d", "4")                   # must evict b, same as before the restart
    assert s2.get("b") is None
    assert s2.get("a") == "1"
    assert s2.get("c") == "3"
    assert s2.get("d") == "4"
    s2.close()


def test_compaction_drops_expired_and_keeps_live_ttl(tmp_path):
    path = str(tmp_path / "wal.log")
    now = [1000.0]
    s = open_store(path, now)
    s.set("a", "1")
    s.expire("a", 30)                  # deadline 1030
    s.set("b", "2")
    s.expire("b", 5)                   # deadline 1005
    now[0] = 1010.0
    assert s.compact() == 2            # a's SET + a's EXPIRE; b is gone
    s.close()
    s2 = open_store(path, now)
    assert s2.get("b") is None
    assert s2.ttl("a") == 20
    s2.close()


def test_stale_tmp_file_is_removed_on_startup(tmp_path):
    path = str(tmp_path / "wal.log")
    with open(path + ".tmp", "w") as f:
        f.write("half-written garbage")
    s = open_store(path, [1000.0])
    assert not os.path.exists(path + ".tmp")
    s.close()


def test_auto_compaction_keeps_log_small(tmp_path):
    path = str(tmp_path / "wal.log")
    now = [1000.0]
    s = open_store(path, now, threshold=10)
    for i in range(50):
        s.set("a", str(i))
    assert len(WAL.read_all(path)) <= 10      # never 50
    s.close()
    s2 = open_store(path, now)
    assert s2.get("a") == "49"
    s2.close()


def test_writes_after_compaction_are_logged(tmp_path):
    path = str(tmp_path / "wal.log")
    now = [1000.0]
    s = open_store(path, now)
    s.set("a", "1")
    s.compact()
    s.set("c", "3")                    # goes to the NEW log file
    s.close()
    s2 = open_store(path, now)
    assert s2.get("a") == "1"
    assert s2.get("c") == "3"
    s2.close()