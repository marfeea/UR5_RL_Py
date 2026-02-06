import socket, struct, msgpack

def send(sock, obj):
    payload = msgpack.packb(obj, use_bin_type=True)
    sock.sendall(struct.pack(">I", len(payload)))
    sock.sendall(payload)

def recvall(sock, n):
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("socket closed")
        buf += chunk
    return buf

def recv_msg(sock):
    header = recvall(sock, 4)
    (length,) = struct.unpack(">I", header)
    payload = recvall(sock, length)
    return msgpack.unpackb(payload, raw=False)

s = socket.socket()
s.connect(("127.0.0.1", 9000))

# Request: [0, msgid, method, params]
# send(s, [0, 1, "test", [123]])

send(s, [0, 1, "getImage", [123]])
recv = recv_msg(s)

print("resp:", recv)  

i = 100
while True:
    i-=1