class Node:
    """One box in the doubly linked list."""

    def __init__(self, key, value):
        self.key = key        # needed later so eviction can delete the map entry
        self.value = value    # the data we are caching
        self.prev = None      # arrow pointing to the node on the left (towards HEAD)
        self.next = None      # arrow pointing to the node on the right (towards TAIL)

class LRUCache:
    """Least Recently Used cache: hash map + doubly linked list."""

    def __init__(self, capacity):
        if capacity <= 0:
            raise ValueError("capacity must be a positive number")
        self.capacity = capacity
        self.map = {}                      # key -> Node

        self.head = Node(None, None)       # dummy: sits on the MOST recent side
        self.tail = Node(None, None)       # dummy: sits on the LEAST recent side
        self.head.next = self.tail         # empty list: head points to tail...
        self.tail.prev = self.head         # ...and tail points back to head

    def __len__(self):
        return len(self.map)
    
    def _remove(self, node):
        """Unlink a node from the list (does NOT touch the map)."""
        left = node.prev
        right = node.next
        left.next = right
        right.prev = left

    def _add_to_front(self, node):
        """Insert a node right after HEAD (= most recently used)."""
        first = self.head.next      # save the old first node BEFORE changing anything
        node.prev = self.head
        node.next = first
        self.head.next = node
        first.prev = node

    def _keys(self):
        """Debug helper: keys from most recent to least recent."""
        result = []
        current = self.head.next
        while current is not self.tail:
            result.append(current.key)
            current = current.next
        return result

    def get(self, key):
        """Return the value for key, or None if missing. Marks it most recent."""
        node = self.map.get(key)
        if node is None:
            return None
        self._remove(node)
        self._add_to_front(node)
        return node.value

    def put(self, key, value):
        """Insert or update. Returns the evicted key if one was evicted, else None."""
        node = self.map.get(key)
        if node is not None:                 # key exists: update + refresh
            node.value = value
            self._remove(node)
            self._add_to_front(node)
            return None

        evicted_key = None
        if len(self.map) >= self.capacity:   # full: evict the least recent
            victim = self.tail.prev
            self._remove(victim)
            del self.map[victim.key]         # keep map and list in sync
            evicted_key = victim.key

        new_node = Node(key, value)
        self._add_to_front(new_node)
        self.map[key] = new_node
        return evicted_key

    def delete(self, key):
        """Remove a key. Returns True if it existed, False if not."""
        node = self.map.get(key)
        if node is None:
            return False
        self._remove(node)       # unlink from the list
        del self.map[key]        # AND remove from the map (keep them in sync!)
        return True

    def pop_lru(self):
        """Remove and return the least recently used key (None if empty)."""
        if not self.map:
            return None
        victim = self.tail.prev
        self._remove(victim)
        del self.map[victim.key]
        return victim.key    

    def items_oldest_first(self):
        """(key, value) pairs from least recent to most recent. Does NOT change the order."""
        result = []
        node = self.tail.prev
        while node is not self.head:
            result.append((node.key, node.value))
            node = node.prev
        return result