import socket, struct, msgpack, threading, itertools, time, sys, os, base64


# ----------------------------
# Msgpack-RPC framing helpers
# ----------------------------
def recvall(sock: socket.socket, n: int) -> bytes:
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("socket closed")
        buf += chunk
    return buf

def send_msg(sock: socket.socket, obj) -> None:
    payload = msgpack.packb(obj, use_bin_type=True)
    sock.sendall(struct.pack(">I", len(payload)))
    sock.sendall(payload)

def recv_msg(sock: socket.socket):
    header = recvall(sock, 4)
    (length,) = struct.unpack(">I", header)
    payload = recvall(sock, length)
    return msgpack.unpackb(payload, raw=False)

# ----------------------------
# Interactive "pseudo-server"
# ----------------------------
class PseudoServerClient:
    def __init__(self, host="127.0.0.1", port=9000):
        self.host = host
        self.port = port
        self.sock = None
        self._stop = threading.Event()
        self._msgid = itertools.count(1)
        self._lock = threading.Lock()
        self._pending = {}
        self._img_counter = itertools.count(1)

    def _save_image_bytes(self, data: bytes) -> str:
        pic_dir = os.path.join(os.getcwd(), "pic")
        os.makedirs(pic_dir, exist_ok=True)
        ts = time.strftime("%Y%m%d_%H%M%S")
        idx = next(self._img_counter)
        filename = f"image_{ts}_{idx}.jpg"
        path = os.path.join(pic_dir, filename)
        with open(path, "wb") as f:
            f.write(data)
        return path

    def connect(self):
        self.sock = socket.socket()
        self.sock.connect((self.host, self.port))
        # Optional: reduce latency
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

    def close(self):
        self._stop.set()
        try:
            if self.sock:
                self.sock.shutdown(socket.SHUT_RDWR)
        except Exception:
            pass
        try:
            if self.sock:
                self.sock.close()
        except Exception:
            pass

    def start_receiver(self):
        t = threading.Thread(target=self._recv_loop, daemon=True)
        t.start()
        return t

    def _recv_loop(self):
        while not self._stop.is_set():
            try:
                resp = recv_msg(self.sock)
                # Response format: [1, msgid, error, result]
                if isinstance(resp, list) and len(resp) >= 4 and resp[0] == 1:
                    _, msgid, err, result = resp[:4]
                    if err is None:
                        method = None
                        with self._lock:
                            method = self._pending.pop(msgid, None)
                        if method == "step" and isinstance(result, (list, tuple)) and len(result) == 4:
                            obs, reward, done, info = result
                            print(f"\n[RECV] msgid={msgid} step -> obs={obs!r}, reward={reward!r}, done={done!r}, info={info!r}")
                            print("> ", end="", flush=True)
                            continue
                        if method == "getImage":
                            try:
                                if isinstance(result, (bytes, bytearray)):
                                    # May be a single JPG OR a msgpack of byte[] list
                                    payload = bytes(result)
                                    try:
                                        unpacked = msgpack.unpackb(payload, raw=False)
                                    except Exception:
                                        unpacked = None

                                    if isinstance(unpacked, list) and all(isinstance(x, (bytes, bytearray)) for x in unpacked):
                                        paths = []
                                        for img in unpacked:
                                            paths.append(self._save_image_bytes(bytes(img)))
                                        print(f"\n[RECV] msgid={msgid} getImage -> saved {len(paths)} images")
                                        for p in paths:
                                            print(f"  - {p}")
                                    else:
                                        path = self._save_image_bytes(payload)
                                        print(f"\n[RECV] msgid={msgid} getImage -> saved {path}")
                                elif isinstance(result, str):
                                    img_bytes = base64.b64decode(result)
                                    path = self._save_image_bytes(img_bytes)
                                    print(f"\n[RECV] msgid={msgid} getImage -> saved {path}")
                                else:
                                    print(f"\n[RECV] msgid={msgid} getImage -> unexpected type {type(result)}")
                            except Exception as e:
                                print(f"\n[RECV] msgid={msgid} getImage -> save failed: {e}")
                            print("> ", end="", flush=True)
                            continue
                        if isinstance(result, (bytes, bytearray)):
                            print(f"\n[RECV] msgid={msgid} result=bytes len={len(result)}")
                        else:
                            print(f"\n[RECV] msgid={msgid} result={result!r}")
                    else:
                        print(f"\n[RECV] msgid={msgid} ERROR={err!r}")
                else:
                    print(f"\n[RECV] (unknown frame) {resp!r}")
                print("> ", end="", flush=True)
            except Exception as e:
                if not self._stop.is_set():
                    print(f"\n[RECV] receiver stopped: {e}")
                self._stop.set()
                break

    def call(self, method: str, params=None):
        if params is None:
            params = []
        msgid = next(self._msgid)
        req = [0, msgid, method, params]
        with self._lock:
            self._pending[msgid] = method
            send_msg(self.sock, req)
        print(f"[SEND] msgid={msgid} method={method} params={params}")

# ----------------------------
# Command bindings
# ----------------------------
HELP = """\
Commands:
  g                -> call getImage [123]
  t <num>          -> call test [num]
  p <text>         -> call ping [text] (if you have such method)
  s <action>       -> call step [action] (old Gym API: obs, reward, done, info)
  step <action>    -> same as above
  raw <method> ... -> call arbitrary method with msgpack params (simple parser)
  h                -> help
  q                -> quit (also Ctrl+C)
Notes:
  - This program keeps running until you quit.
  - Responses are printed asynchronously by a receiver thread.
"""

def print_prompt():
    print("> ", end="", flush=True)

def cmd_help():
    print(HELP)
    print_prompt()

def cmd_getimage(cli: PseudoServerClient):
    cli.call("getImage", [123])
    print_prompt()

def cmd_test(cli: PseudoServerClient, arg: str):
    try:
        n = int(arg.strip())
    except Exception:
        print("[ERR] usage: t <num>")
        print_prompt()
        return
    cli.call("test", [n])
    print_prompt()

def cmd_ping(cli: PseudoServerClient, text: str):
    cli.call("ping", [text])
    print_prompt()

def cmd_step(cli: PseudoServerClient, arg: str):
    cli.call("move", [0.05,0,0.05])
    print_prompt()

def parse_token(tok: str):
    tl = tok.lower()
    if tl in ("true", "false"):
        return tl == "true"
    if tl in ("null", "none"):
        return None
    # int
    try:
        if tok.startswith("0x") or tok.startswith("0X"):
            return int(tok, 16)
        return int(tok)
    except Exception:
        pass
    # float
    try:
        return float(tok)
    except Exception:
        pass
    return tok  # string

def cmd_raw(cli: PseudoServerClient, line: str):
    parts = line.split()
    if len(parts) < 2:
        print("[ERR] usage: raw <method> [params...]")
        print_prompt()
        return
    method = parts[1]
    raw_params = parts[2:]
    params = [parse_token(x) for x in raw_params]
    cli.call(method, params)
    print_prompt()

def cmd_unknown():
    print("[ERR] unknown command. type 'h' for help.")
    print_prompt()

def dispatch_command(cli: PseudoServerClient, line: str) -> bool:
    if line in ("q", "quit", "exit"):
        return False
    if line in ("h", "help", "?"):
        cmd_help()
        return True

    if line == "g":
        cmd_getimage(cli)
        return True

    if line.startswith("t "):
        cmd_test(cli, line.split(" ", 1)[1])
        return True

    if line.startswith("p "):
        cmd_ping(cli, line.split(" ", 1)[1])
        return True

    if line == "s" or line == "step":
        cmd_step(cli, None)
        return True

    if line.startswith("s "):
        cmd_step(cli, line.split(" ", 1)[1])
        return True

    if line.startswith("step "):
        cmd_step(cli, line.split(" ", 1)[1])
        return True

    if line.startswith("raw "):
        cmd_raw(cli, line)
        return True

    cmd_unknown()
    return True

def main():
    cli = PseudoServerClient("127.0.0.1", 9000)
    cli.connect()
    cli.start_receiver()

    print("[OK] connected.")
    print(HELP)
    print_prompt()

    try:
        while True:
            line = sys.stdin.readline()
            if not line:
                time.sleep(0.05)
                continue
            line = line.strip()
            if not line:
                print_prompt()
                continue

            if not dispatch_command(cli, line):
                break

    except KeyboardInterrupt:
        pass
    finally:
        cli.close()
        print("\n[OK] exited.")

if __name__ == "__main__":
    main()
