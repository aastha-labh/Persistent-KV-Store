import socket


class Client:
    """Tiny client for the text protocol."""

    def __init__(self, host="127.0.0.1", port=6399):
        self.sock = socket.create_connection((host, port))
        self.reader = self.sock.makefile("r", encoding="utf-8", newline="\n")

    def command(self, line):
        """Send one command line, return the server's reply (without newline)."""
        if "\n" in line:
            raise ValueError("a command must be a single line")
        self.sock.sendall((line + "\n").encode("utf-8"))
        reply = self.reader.readline()
        if reply == "":
            raise ConnectionError("server closed the connection")
        return reply.rstrip("\n")

    def close(self):
        self.reader.close()
        self.sock.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        self.close()