import threading
import pytest
import time
from pykv.store import Store
from pykv.server import KVServer
from pykv.client import Client


@pytest.fixture
def server():
    srv = KVServer(Store(capacity=1000), port=0)    # port 0 = any free port
    srv.start()
    yield srv
    srv.stop()


def test_set_and_get_over_network(server):
    with Client(port=server.port) as c:
        assert c.command("SET name Asha") == "OK"
        assert c.command("GET name") == "VALUE Asha"
        assert c.command("GET nope") == "NOT_FOUND"


def test_value_with_spaces(server):
    with Client(port=server.port) as c:
        c.command("SET greeting hello big world")
        assert c.command("GET greeting") == "VALUE hello big world"


def test_errors_are_returned_not_crashed(server):
    with Client(port=server.port) as c:
        assert c.command("FLY away") == "ERR unknown command 'FLY'"
        assert c.command("GET") == "ERR wrong number of arguments for 'GET'"
        assert c.command("SET a 1") == "OK"        # still alive after errors


def test_two_clients_share_the_same_store(server):
    with Client(port=server.port) as c1, Client(port=server.port) as c2:
        c1.command("SET shared 42")
        assert c2.command("GET shared") == "VALUE 42"


def test_server_survives_a_client_disconnecting(server):
    c1 = Client(port=server.port)
    c1.command("SET a 1")
    c1.close()
    with Client(port=server.port) as c2:
        assert c2.command("GET a") == "VALUE 1"


def test_many_clients_at_the_same_time(server):
    def worker(n):
        with Client(port=server.port) as c:
            for i in range(50):
                c.command(f"SET w{n}-{i} {i}")

    threads = [threading.Thread(target=worker, args=(n,)) for n in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    with Client(port=server.port) as c:
        for n in range(8):
            for i in range(50):
                assert c.command(f"GET w{n}-{i}") == f"VALUE {i}"

def test_background_thread_purges_expired_keys():
    now = [1000.0]
    store = Store(capacity=10, clock=lambda: now[0])
    srv = KVServer(store, port=0, purge_interval=0.05)
    srv.start()
    try:
        with Client(port=srv.port) as c:
            c.command("SET a 1")
            c.command("EXPIRE a 5")
            assert len(store) == 1
            now[0] += 10                      # the key is now expired, but nobody reads it
            for _ in range(60):               # wait up to ~3 seconds for the cleaner
                if len(store) == 0:
                    break
                time.sleep(0.05)
            assert len(store) == 0            # removed by the background thread
    finally:
        srv.stop()