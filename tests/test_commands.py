from pykv.store import Store
from pykv.commands import execute


def make_store():
    now = [1000.0]                          # a list so the lambda can read the latest value
    return Store(capacity=10, clock=lambda: now[0]), now


def test_set_and_get():
    s, _ = make_store()
    assert execute(s, "SET a 1") == "OK"
    assert execute(s, "GET a") == "VALUE 1"


def test_get_missing():
    s, _ = make_store()
    assert execute(s, "GET nope") == "NOT_FOUND"


def test_value_with_spaces():
    s, _ = make_store()
    execute(s, "SET greeting hello big world")
    assert execute(s, "GET greeting") == "VALUE hello big world"


def test_del():
    s, _ = make_store()
    execute(s, "SET a 1")
    assert execute(s, "DEL a") == "OK"
    assert execute(s, "DEL a") == "NOT_FOUND"
    assert execute(s, "GET a") == "NOT_FOUND"


def test_commands_are_case_insensitive():
    s, _ = make_store()
    assert execute(s, "set a 1") == "OK"
    assert execute(s, "gEt a") == "VALUE 1"


def test_unknown_command():
    s, _ = make_store()
    assert execute(s, "FLY away") == "ERR unknown command 'FLY'"


def test_wrong_number_of_arguments():
    s, _ = make_store()
    assert execute(s, "GET") == "ERR wrong number of arguments for 'GET'"
    assert execute(s, "GET a b") == "ERR wrong number of arguments for 'GET'"
    assert execute(s, "SET a") == "ERR wrong number of arguments for 'SET'"


def test_empty_line():
    s, _ = make_store()
    assert execute(s, "") == "ERR empty command"
    assert execute(s, "   \n") == "ERR empty command"


def test_expire_requires_integer():
    s, _ = make_store()
    execute(s, "SET a 1")
    assert execute(s, "EXPIRE a soon") == "ERR value is not an integer"


def test_expire_and_ttl():
    s, now = make_store()
    execute(s, "SET a 1")
    assert execute(s, "TTL a") == "TTL -1"
    assert execute(s, "EXPIRE a 30") == "OK"
    now[0] += 10
    assert execute(s, "TTL a") == "TTL 20"
    now[0] += 25
    assert execute(s, "GET a") == "NOT_FOUND"
    assert execute(s, "TTL a") == "TTL -2"


def test_expire_missing_key():
    s, _ = make_store()
    assert execute(s, "EXPIRE nope 10") == "NOT_FOUND"