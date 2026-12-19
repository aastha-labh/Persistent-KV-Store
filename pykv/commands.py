import math

# command name -> how many arguments it needs
ARITY = {"SET": 2, "GET": 1, "DEL": 1, "EXPIRE": 2, "TTL": 1}


def execute(store, line):
    """Run one text command against the store and return the text reply."""
    parts = line.strip().split(maxsplit=2)
    if not parts:
        return "ERR empty command"

    cmd = parts[0].upper()
    args = parts[1:]

    if cmd not in ARITY:
        return f"ERR unknown command '{cmd}'"
    if len(args) != ARITY[cmd]:
        return f"ERR wrong number of arguments for '{cmd}'"

    if cmd == "SET":
        store.set(args[0], args[1])
        return "OK"

    if cmd == "GET":
        value = store.get(args[0])
        return "NOT_FOUND" if value is None else f"VALUE {value}"

    if cmd == "DEL":
        return "OK" if store.delete(args[0]) else "NOT_FOUND"

    if cmd == "EXPIRE":
        try:
            seconds = int(args[1])
        except ValueError:
            return "ERR value is not an integer"
        return "OK" if store.expire(args[0], seconds) else "NOT_FOUND"

    if cmd == "TTL":
        remaining = store.ttl(args[0])
        if remaining >= 0:
            remaining = math.ceil(remaining)   # 19.3 seconds left -> report 20
        return f"TTL {remaining}"