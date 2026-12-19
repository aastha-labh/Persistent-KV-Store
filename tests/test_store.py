from pykv.store import Store


class FakeClock:
    """A clock we control by hand, so tests never need sleep()."""
    def __init__(self, start=1000.0):
        self.now = start

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


def make_store(capacity=10):
    clock = FakeClock()
    return Store(capacity=capacity, clock=clock), clock


def test_set_and_get():
    s, _ = make_store()
    s.set("a", "1")
    assert s.get("a") == "1"


def test_get_missing_returns_none():
    s, _ = make_store()
    assert s.get("nope") is None


def test_delete():
    s, _ = make_store()
    s.set("a", "1")
    assert s.delete("a") is True
    assert s.get("a") is None
    assert s.delete("a") is False


def test_key_alive_before_deadline():
    s, clock = make_store()
    s.set("a", "1")
    s.expire("a", 30)
    clock.advance(29)
    assert s.get("a") == "1"


def test_key_expires_after_deadline():
    s, clock = make_store()
    s.set("a", "1")
    s.expire("a", 30)
    clock.advance(31)
    assert s.get("a") is None


def test_expires_exactly_at_deadline():
    s, clock = make_store()
    s.set("a", "1")
    s.expire("a", 30)
    clock.advance(30)
    assert s.get("a") is None


def test_set_clears_old_ttl():
    s, clock = make_store()
    s.set("a", "1")
    s.expire("a", 30)
    s.set("a", "2")               # overwrite: TTL must be gone
    clock.advance(100)
    assert s.get("a") == "2"
    assert s.ttl("a") == -1


def test_eviction_cleans_expires():
    s, _ = make_store(capacity=2)
    s.set("a", "1")
    s.expire("a", 100)
    s.set("b", "2")
    s.set("c", "3")               # evicts "a" (least recent)
    assert s.get("a") is None
    assert "a" not in s.expires   # no leaked TTL entry


def test_expire_missing_key_returns_false():
    s, _ = make_store()
    assert s.expire("nope", 10) is False


def test_expire_nonpositive_deletes_key():
    s, _ = make_store()
    s.set("a", "1")
    assert s.expire("a", 0) is True
    assert s.get("a") is None


def test_ttl_values():
    s, clock = make_store()
    assert s.ttl("nope") == -2
    s.set("a", "1")
    assert s.ttl("a") == -1
    s.expire("a", 30)
    clock.advance(10)
    assert s.ttl("a") == 20


def test_delete_expired_key_returns_false():
    s, clock = make_store()
    s.set("a", "1")
    s.expire("a", 5)
    clock.advance(10)
    assert s.delete("a") is False


def test_lazy_expiry_removes_from_cache_and_expires():
    s, clock = make_store()
    s.set("a", "1")
    s.expire("a", 5)
    clock.advance(10)
    assert s.get("a") is None
    assert len(s) == 0
    assert "a" not in s.expires

def test_purge_removes_expired_keys_nobody_read():
    s, clock = make_store()
    s.set("a", "1")
    s.set("b", "2")
    s.expire("a", 5)
    s.expire("b", 5)
    clock.advance(10)
    assert len(s) == 2                 # lazy expiry never ran: both still in memory
    assert s.purge_expired() == 2
    assert len(s) == 0
    assert s.expires == {}


def test_purge_keeps_live_keys():
    s, clock = make_store()
    s.set("old", "1")
    s.set("new", "2")
    s.set("forever", "3")              # no TTL at all
    s.expire("old", 5)
    s.expire("new", 100)
    clock.advance(10)
    assert s.purge_expired() == 1
    assert s.get("old") is None
    assert s.get("new") == "2"
    assert s.get("forever") == "3"


def test_purge_with_nothing_to_remove():
    s, _ = make_store()
    s.set("a", "1")
    assert s.purge_expired() == 0   