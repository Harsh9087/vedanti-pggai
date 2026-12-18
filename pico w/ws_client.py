# Lightweight RFC 6455 WebSocket client for MicroPython (Raspberry Pi Pico W)
import ubinascii
import urandom
import usocket as socket
import uselect

try:
    import ussl as ssl
except ImportError:
    ssl = None

OP_CONT = 0x0
OP_TEXT = 0x1
OP_BIN = 0x2
OP_CLOSE = 0x8
OP_PING = 0x9
OP_PONG = 0xA


def _parse_ws_url(url):
    if url.startswith("wss://"):
        secure = True
        rest = url[6:]
        default_port = 443
    elif url.startswith("ws://"):
        secure = False
        rest = url[5:]
        default_port = 80
    else:
        raise ValueError("URL must start with ws:// or wss://")

    slash = rest.find("/")
    if slash == -1:
        host_port = rest
        path = "/"
    else:
        host_port = rest[:slash]
        path = rest[slash:]

    if ":" in host_port:
        host, port_str = host_port.split(":", 1)
        port = int(port_str)
    else:
        host = host_port
        port = default_port

    return secure, host, port, path


class WebSocketClient:
    def __init__(self, url):
        self.secure, self.host, self.port, self.path = _parse_ws_url(url)
        self.sock = None
        self.poller = None
        self._rx_extra = b""
        self._tx_buf = bytearray(2060)

    def connect(self, timeout_s=10):
        addr = socket.getaddrinfo(self.host, self.port)[0][-1]
        raw_sock = socket.socket()
        raw_sock.settimeout(timeout_s)
        try:
            raw_sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except Exception:
            pass
        raw_sock.connect(addr)

        if self.secure:
            if ssl is None:
                raise RuntimeError("SSL module unavailable for wss://")
            self.sock = ssl.wrap_socket(raw_sock, server_hostname=self.host)
        else:
            self.sock = raw_sock

        key_bytes = bytes(urandom.getrandbits(8) for _ in range(16))
        sec_key = ubinascii.b2a_base64(key_bytes).decode().strip()

        req = (
            "GET {} HTTP/1.1\r\n"
            "Host: {}:{}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            "Sec-WebSocket-Key: {}\r\n"
            "Sec-WebSocket-Version: 13\r\n"
            "\r\n"
        ).format(self.path, self.host, self.port, sec_key)

        self._send_all(req.encode())

        # Read HTTP 101 response headers without discarding trailing frame bytes
        header_buf = b""
        while b"\r\n\r\n" not in header_buf:
            chunk = self.sock.recv(256)
            if not chunk:
                raise OSError("WebSocket handshake closed early")
            header_buf += chunk
            if len(header_buf) > 4096:
                raise OSError("WebSocket handshake header too large")

        sep_idx = header_buf.find(b"\r\n\r\n")
        head = header_buf[:sep_idx]
        self._rx_extra = header_buf[sep_idx + 4 :]

        status_line = head.split(b"\r\n", 1)[0]
        if b"101" not in status_line:
            raise OSError("WebSocket upgrade failed: {}".format(status_line))

        self.poller = uselect.poll()
        self.poller.register(self.sock, uselect.POLLIN)

    def close(self):
        if self.sock:
            try:
                self._send_frame(OP_CLOSE, b"")
            except Exception:
                pass
            try:
                self.sock.close()
            except Exception:
                pass
        self.sock = None
        self.poller = None
        self._rx_extra = b""
        self._tx_buf = bytearray(2060)

    def has_data(self, timeout_ms=0):
        if self._rx_extra:
            return True
        if not self.poller:
            return False
        events = self.poller.poll(timeout_ms)
        return bool(events)

    def send_text(self, text):
        self._send_frame(OP_TEXT, text.encode("utf-8"))

    def send_binary(self, data):
        self._send_frame(OP_BIN, data)

    def recv_frame(self):
        """Read one WebSocket frame. Returns (opcode, payload_bytes)."""
        hdr = self._recv_exact(2)
        b1, b2 = hdr[0], hdr[1]
        opcode = b1 & 0x0F
        masked = bool(b2 & 0x80)
        length = b2 & 0x7F

        if length == 126:
            ext = self._recv_exact(2)
            length = (ext[0] << 8) | ext[1]
        elif length == 127:
            ext = self._recv_exact(8)
            length = 0
            for b in ext:
                length = (length << 8) | b

        mask_key = self._recv_exact(4) if masked else None
        payload = self._recv_exact(length) if length > 0 else b""

        if masked and mask_key:
            arr = bytearray(payload)
            for i in range(length):
                arr[i] ^= mask_key[i & 3]
            payload = bytes(arr)

        if opcode == OP_PING:
            self._send_frame(OP_PONG, payload)
            return opcode, payload

        return opcode, payload

    def _send_frame(self, opcode, data):
        length = len(data)
        header = bytearray()
        header.append(0x80 | (opcode & 0x0F))

        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header.append(0x80 | 126)
            header.append((length >> 8) & 0xFF)
            header.append(length & 0xFF)
        else:
            header.append(0x80 | 127)
            for shift in (56, 48, 40, 32, 24, 16, 8, 0):
                header.append((length >> shift) & 0xFF)

        # Zero mask key keeps RFC 6455 compliance without per-byte XOR CPU cost on RP2040
        header.extend(b"\x00\x00\x00\x00")
        hdr_len = len(header)
        total = hdr_len + length
        if total <= len(self._tx_buf):
            mv = memoryview(self._tx_buf)
            mv[:hdr_len] = header
            if length > 0:
                mv[hdr_len:total] = data
            self._send_all(mv[:total])
        else:
            if length > 0:
                header.extend(data)
            self._send_all(bytes(header))

    def _send_all(self, data):
        mv = memoryview(data)
        sent = 0
        total = len(data)
        while sent < total:
            n = self.sock.send(mv[sent:])
            if n is None or n == 0:
                raise OSError("Socket send failed")
            sent += n

    def _recv_exact(self, n):
        buf = bytearray(n)
        mv = memoryview(buf)
        got = 0
        if self._rx_extra:
            take = min(n, len(self._rx_extra))
            mv[:take] = self._rx_extra[:take]
            self._rx_extra = self._rx_extra[take:]
            got = take
        while got < n:
            chunk = self.sock.recv(n - got)
            if not chunk:
                raise OSError("WebSocket disconnected")
            size = len(chunk)
            mv[got : got + size] = chunk
            got += size
        return bytes(buf)
