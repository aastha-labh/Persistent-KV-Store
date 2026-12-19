import socket

server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
server.bind(("127.0.0.1", 6399))
server.listen()
print("listening on 127.0.0.1:6399")

conn, addr = server.accept()              # blocks until a client connects
print("client connected from", addr)
with conn:
    reader = conn.makefile("r", encoding="utf-8", newline="\n")
    for line in reader:                   # one iteration per line received
        print("got:", line.strip())
        conn.sendall(("ECHO " + line).encode("utf-8"))
print("client disconnected")