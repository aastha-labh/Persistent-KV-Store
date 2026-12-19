import socket
import threading
from pykv.commands import execute


class KVServer:
    """TCP server: one thread per client, one lock around the store."""

    def __init__(self, store, host="127.0.0.1", port=6399):
        self.store = store
        self.lock = threading.Lock()
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind((host, port))
        self.sock.listen()
        self.port = self.sock.getsockname()[1]    # the real port (useful when port=0)
        self.running = False
        self.connections = set()

    def start(self):
        """Start accepting clients in a background thread."""
        self.running = True
        threading.Thread(target=self._accept_loop, daemon=True).start()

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
        self.sock.close()
        for conn in list(self.connections):
            try:
                conn.close()
            except OSError:
                pass