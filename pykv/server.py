import argparse
import socket
import threading
import time
from pykv.commands import execute
from pykv.store import Store


class KVServer:
    """TCP server: one thread per client, one lock around the store."""

    def __init__(self, store, host="127.0.0.1", port=6399, purge_interval=1.0):
        self.store = store
        self.lock = threading.Lock()
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind((host, port))
        self.sock.listen()
        self.port = self.sock.getsockname()[1]    # the real port (useful when port=0)
        self.purge_interval = purge_interval
        self.running = False
        self.stop_event = threading.Event()
        self.connections = set()

    def start(self):
        """Start accepting clients and cleaning expired keys, in background threads."""
        self.running = True
        threading.Thread(target=self._accept_loop, daemon=True).start()
        threading.Thread(target=self._purge_loop, daemon=True).start()

    def _purge_loop(self):
        """Active expiry: every purge_interval seconds, remove expired keys."""
        while not self.stop_event.wait(self.purge_interval):   # sleeps, wakes early on stop
            with self.lock:                                    # same lock as client commands
                self.store.purge_expired()

    def _accept_loop(self):
        while self.running:
            try:
                conn, _ = self.sock.accept()
            except OSError:                        # socket was closed by stop()
                break
            self.connections.add(conn)
            threading.Thread(target=self._handle_client, args=(conn,),
                             daemon=True).start()

    def _handle_client(self, conn):
        try:
            with conn:
                reader = conn.makefile("r", encoding="utf-8", newline="\n")
                for line in reader:                # one iteration per command
                    with self.lock:                # only one thread touches the store
                        reply = execute(self.store, line)
                    conn.sendall((reply + "\n").encode("utf-8"))
        except (OSError, ValueError):              # client vanished or sent bad bytes
            pass
        finally:
            self.connections.discard(conn)

    def stop(self):
        self.running = False
        self.stop_event.set()
        self.sock.close()
        for conn in list(self.connections):
            try:
                conn.close()
            except OSError:
                pass


def main():
    parser = argparse.ArgumentParser(description="PyKV: a small persistent key-value store")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=6399)
    parser.add_argument("--wal", default="pykv.log", help="path of the write-ahead log")
    parser.add_argument("--capacity", type=int, default=1000, help="max keys (LRU eviction)")
    parser.add_argument("--no-fsync", action="store_true",
                        help="flush to the OS only (faster, less durable)")
    parser.add_argument("--compact-threshold", type=int, default=1000,
                        help="compact the log when it reaches this many lines")
    args = parser.parse_args()

    store = Store(capacity=args.capacity, wal_path=args.wal, fsync=not args.no_fsync,
                  compact_threshold=args.compact_threshold)
    server = KVServer(store, host=args.host, port=args.port)
    server.start()
    print(f"PyKV listening on {args.host}:{server.port} "
          f"(log={args.wal}, capacity={args.capacity}, keys recovered={len(store)})",
          flush=True)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nshutting down")
    finally:
        server.stop()
        store.close()


if __name__ == "__main__":
    main()