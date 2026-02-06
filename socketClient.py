import socket
import struct
import threading
import msgpack


class MsgpackRpcClient:
    """
    Minimal Msgpack-RPC-over-TCP client that matches the Unity server framing:
      [4-byte big-endian length][msgpack payload]

    Request payload (msgpack array):
      [0, msgid, method(str), params(array)]

    Response payload (msgpack array):
      [1, msgid, error, result]
    """

    def __init__(self, host="127.0.0.1", port=9000, timeout=5.0):
        self.host = host
        self.port = port
        self.timeout = timeout

        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.settimeout(timeout)
        self._sock.connect((host, port))

        self._lock = threading.Lock()
        self._next_msgid = 1

    def close(self):
        with self._lock:
            try:
                self._sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                self._sock.close()
            except OSError:
                pass

    def send(self, method: str, *params):
        """
        Send an RPC request and wait for its response.
        You do NOT need to manage msgid.

        Args:
            method: RPC method name, e.g. "test"
            *params: positional parameters, e.g. client.send("test", 123)

        Returns:
            result from server

        Raises:
            TimeoutError, ConnectionError, RuntimeError
        """
        if not isinstance(method, str) or not method:
            raise ValueError("method must be a non-empty string")

        with self._lock:
            msgid = self._next_msgid
            self._next_msgid += 1

            # Request: [0, msgid, method, params_array]
            req = [0, msgid, method, list(params)]
            payload = msgpack.packb(req, use_bin_type=True)

            # Frame: [len][payload]
            self._send_frame(payload)

            # Read response frame
            resp = self._recv_frame()
            return self._parse_response(resp, expected_msgid=msgid)

    # ---------------- internal helpers ----------------

    def _send_frame(self, payload: bytes):
        try:
            self._sock.sendall(struct.pack(">I", len(payload)))
            self._sock.sendall(payload)
        except socket.timeout as e:
            raise TimeoutError("send timed out") from e
        except OSError as e:
            raise ConnectionError(f"send failed: {e}") from e

    def _recv_frame(self):
        try:
            prefix = self._read_exact(4)
            (n,) = struct.unpack(">I", prefix)
            if n <= 0 or n > 10 * 1024 * 1024:
                raise RuntimeError(f"invalid frame length: {n}")
            data = self._read_exact(n)
            return msgpack.unpackb(data, raw=False)  # -> list/objects
        except socket.timeout as e:
            raise TimeoutError("recv timed out") from e
        except OSError as e:
            raise ConnectionError(f"recv failed: {e}") from e

    def _read_exact(self, n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            chunk = self._sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("server closed connection")
            buf += chunk
        return buf

    @staticmethod
    def _parse_response(resp, expected_msgid: int):
        # Expect: [1, msgid, error, result]
        if not isinstance(resp, (list, tuple)) or len(resp) < 4:
            raise RuntimeError(f"bad response: {resp}")

        msg_type = int(resp[0])
        msgid = int(resp[1])
        error = resp[2]
        result = resp[3]

        if msg_type != 1:
            raise RuntimeError(f"unexpected msg_type={msg_type}, resp={resp}")
        if msgid != expected_msgid:
            raise RuntimeError(f"msgid mismatch: expected {expected_msgid}, got {msgid}")

        if error is not None:
            raise RuntimeError(f"rpc error: {error}")

        return result


# ---------------- example ----------------
if __name__ == "__main__":
    client = MsgpackRpcClient("127.0.0.1", 9000, timeout=5.0)
    try:
        print(client.send("test"))          # -> "OK"
        print(client.send("test", 123))     # -> "OK param0=123"
    finally:
        client.close()
