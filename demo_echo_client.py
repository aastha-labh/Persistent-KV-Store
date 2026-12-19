import socket

sock = socket.create_connection(("127.0.0.1", 6399))
reader = sock.makefile("r", encoding="utf-8", newline="\n")
for text in ["hello", "second line"]:
    sock.sendall((text + "\n").encode("utf-8"))
    print("reply:", reader.readline().strip())
sock.close()