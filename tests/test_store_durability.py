from pykv.store import Store


def open_store(path, now, capacity=10):
    return Store(capacity=capacity, clock=lambda: now[0], wal_path=path)


def test_data_survives_restart(tmp_path):
    path = str(tmp_path / "wal.log")
    now = [1000.0]
    s = open_store(path, now)
    s.set("a", "1")
    s.set("b", "hello world")
    s.close()
    s2 = open_store(path, now)
    assert s2.get("a") == "1"
    assert s2.get("b") == "hello world"
    s2.close()


def test_delete_survives_restart(tmp_path):
    path = str(tmp_path / "wal.log")
    now = [1000.0]
    s = open_store(path, now)
    s.set("a", "1")
    s.set("b", "2")
    s.delete("a")
    s.close()
    s2 = open_store(path, now)
    assert s2.get("a") is None
    assert s2.get("b") == "2"
    s2.close()


def test_ttl_deadline_survives_restart(tmp_path):
    path = str(tmp_path / "wal.log")
    now = [1000.0]
    s = open_store(path, now)
    s.set("a", "1")
    s.expire("a", 30)                    # deadline = 1030
    s.close()

    now[0] = 1010.0                      # restart BEFORE the deadline
    s2 = open_store(path, now)
    assert s2.get("a") == "1"
    assert s2.ttl("a") == 20
    s2.close()

    now[0] = 1100.0                      # restart AFTER the deadline
    s3 = open_store(path, now)
    assert s3.get("a") is None
    s3.close()


def test_overwrite_clears_ttl_after_restart(tmp_path):
    path = str(tmp_path / "wal.log")
    now = [1000.0]
    s = open_store(path, now)
    s.set("a", "1")
    s.expire("a", 30)
    s.set("a", "2")                      # clears the TTL
    s.close()
    now[0] = 1100.0
    s2 = open_store(path, now)
    assert s2.get("a") == "2"
    s2.close()


def test_eviction_survives_restart(tmp_path):
    path = str(tmp_path / "wal.log")
    now = [1000.0]
    s = open_store(path, now, capacity=2)
    s.set("a", "1")
    s.set("b", "2")
    s.set("c", "3")                      # evicts "a"
    s.close()
    s2 = open_store(path, now, capacity=2)
    assert s2.get("a") is None
    assert s2.get("b") == "2"
    assert s2.get("c") == "3"
    assert len(s2) == 2
    s2.close()


def test_restart_with_smaller_capacity_trims_oldest(tmp_path):
    path = str(tmp_path / "wal.log")
    now = [1000.0]
    s = open_store(path, now, capacity=10)
    for k in ["a", "b", "c", "d"]:
        s.set(k, k)
    s.close()
    s2 = open_store(path, now, capacity=2)
    assert len(s2) == 2
    assert s2.get("a") is None and s2.get("b") is None
    assert s2.get("c") == "c" and s2.get("d") == "d"
    s2.close()