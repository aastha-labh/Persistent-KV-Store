import random
import pytest
from pykv.lru_cache import LRUCache


def check_invariant(cache):
    """The rule that must ALWAYS be true: list and map describe the same keys."""
    keys = cache._keys()                              # forward walk: HEAD -> TAIL
    assert len(keys) == len(set(keys))                # no duplicates in the list
    assert set(keys) == set(cache.map.keys())         # list and map agree
    assert len(cache) <= cache.capacity               # never over capacity

    backward = []                                     # backward walk: TAIL -> HEAD
    node = cache.tail.prev
    while node is not cache.head:
        backward.append(node.key)
        node = node.prev
    assert backward == keys[::-1]                     # prev and next arrows agree


def test_new_cache_is_empty():
    c = LRUCache(3)
    assert len(c) == 0
    assert c._keys() == []


def test_put_then_get():
    c = LRUCache(3)
    c.put("A", 1)
    assert c.get("A") == 1


def test_get_missing_key_returns_none():
    c = LRUCache(3)
    assert c.get("nope") is None


def test_evicts_least_recently_used():
    c = LRUCache(3)
    c.put("A", 1)
    c.put("B", 2)
    c.put("C", 3)
    assert c.put("D", 4) == "A"          # A was oldest, so A is evicted
    assert c.get("A") is None
    assert c._keys() == ["D", "C", "B"]


def test_get_protects_key_from_eviction():
    # your paper exercise from Step 1
    c = LRUCache(3)
    c.put("A", 1)
    c.put("B", 2)
    c.put("C", 3)
    c.get("A")                            # A becomes most recent
    assert c.put("D", 4) == "B"           # so B is the victim, not A
    assert c._keys() == ["D", "A", "C"]


def test_update_existing_key_does_not_evict():
    c = LRUCache(2)
    c.put("A", 1)
    c.put("B", 2)
    assert c.put("A", 99) is None         # update, no eviction
    assert len(c) == 2
    assert c.get("A") == 99
    assert c.get("B") == 2


def test_update_refreshes_recency():
    c = LRUCache(2)
    c.put("A", 1)
    c.put("B", 2)
    c.put("A", 99)                        # A is now most recent
    c.put("C", 3)                         # evicts B, not A
    assert c.get("B") is None
    assert c.get("A") == 99


def test_capacity_one():
    c = LRUCache(1)
    c.put("A", 1)
    assert c.put("B", 2) == "A"
    assert c.get("A") is None
    assert c.get("B") == 2


def test_invalid_capacity_raises():
    with pytest.raises(ValueError):
        LRUCache(0)
    with pytest.raises(ValueError):
        LRUCache(-5)


def test_invariant_holds_after_many_evictions():
    c = LRUCache(3)
    for i in range(10):
        c.put(f"k{i}", i)
        check_invariant(c)
    assert c._keys() == ["k9", "k8", "k7"]


def test_random_operations_match_simple_model():
    """Compare our fast cache against a slow but obviously-correct version."""
    random.seed(42)
    capacity = 4
    cache = LRUCache(capacity)

    order = []        # model: most recent first (a plain Python list)
    data = {}         # model: key -> value

    for step in range(2000):
        key = f"k{random.randint(0, 9)}"
        if random.random() < 0.5:                         # PUT
            value = step
            cache.put(key, value)
            if key in data:
                order.remove(key)
            elif len(data) >= capacity:
                victim = order.pop()                      # last = least recent
                del data[victim]
            order.insert(0, key)
            data[key] = value
        else:                                             # GET
            result = cache.get(key)
            if key in data:
                order.remove(key)
                order.insert(0, key)
                assert result == data[key]
            else:
                assert result is None

        assert cache._keys() == order                     # same order as the model
        check_invariant(cache)

def test_delete_existing_key():
    c = LRUCache(3)
    c.put("A", 1)
    c.put("B", 2)
    assert c.delete("A") is True
    assert c.get("A") is None
    assert len(c) == 1
    assert c._keys() == ["B"]
    check_invariant(c)


def test_delete_missing_key_returns_false():
    c = LRUCache(3)
    assert c.delete("nope") is False

def test_pop_lru_removes_oldest():
    c = LRUCache(3)
    c.put("A", 1)
    c.put("B", 2)
    c.put("C", 3)
    assert c.pop_lru() == "A"
    assert c._keys() == ["C", "B"]
    check_invariant(c)


def test_pop_lru_on_empty_returns_none():
    assert LRUCache(3).pop_lru() is None

def test_items_oldest_first_does_not_change_order():
    c = LRUCache(3)
    c.put("A", 1)
    c.put("B", 2)
    c.put("C", 3)
    assert c.items_oldest_first() == [("A", 1), ("B", 2), ("C", 3)]
    assert c._keys() == ["C", "B", "A"]