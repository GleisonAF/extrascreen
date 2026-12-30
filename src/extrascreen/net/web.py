"""Cliente web embutido: HTTP + WebSocket na mesma porta 28252.

Se a conexão começa com ``GET``, ela é HTTP: ``/`` devolve a página do
cliente web e ``/ws`` vira um WebSocket que transporta exatamente os mesmos
pacotes do protocolo spacedesk (o JavaScript monta IDENTIFICATION, ACK, PING,
toque…). Assim a mesma ``ClientSession`` atende o app oficial e o navegador.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import logging
import struct
from importlib import resources

log = logging.getLogger(__name__)
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC11B85"
MAX_MESSAGE = 1024 * 1024


class PrefixedReader:
    """StreamReader que devolve primeiro bytes já lidos (usados para detectar HTTP)."""

    def __init__(self, prefix: bytes, reader: asyncio.StreamReader):
        self._prefix = prefix
        self._reader = reader

    async def readexactly(self, n: int) -> bytes:
        if self._prefix:
            head, self._prefix = self._prefix[:n], self._prefix[n:]
            if len(head) == n:
                return head
            return head + await self._reader.readexactly(n - len(head))
        return await self._reader.readexactly(n)

    async def readuntil(self, sep: bytes) -> bytes:
        data = self._prefix
        self._prefix = b""
        while sep not in data:
            chunk = await self._reader.read(4096)
            if not chunk:
                raise asyncio.IncompleteReadError(data, None)
            data += chunk
            if len(data) > 16384:
                raise ValueError("cabeçalho HTTP grande demais")
        idx = data.index(sep) + len(sep)
        self._prefix = data[idx:]
        return data[:idx]


class WebSocketStream:
    """Adapta um WebSocket à interface reader/writer usada pela sessão."""

    def __init__(self, reader: PrefixedReader, writer: asyncio.StreamWriter):
        self._raw_reader = reader
        self._raw_writer = writer
        self.reader = asyncio.StreamReader(limit=8 * MAX_MESSAGE)
        self._pump_task = asyncio.create_task(self._pump())
        self.closed = False

    # --- writer -----------------------------------------------------------
    def write(self, data: bytes) -> None:
        if self.closed:
            return
        n = len(data)
        if n < 126:
            head = struct.pack("!BB", 0x82, n)
        elif n < 65536:
            head = struct.pack("!BBH", 0x82, 126, n)
        else:
            head = struct.pack("!BBQ", 0x82, 127, n)
        self._raw_writer.write(head + data)

    async def drain(self) -> None:
        await self._raw_writer.drain()

    def close(self) -> None:
        if not self.closed:
            self.closed = True
            try:
                self._raw_writer.write(b"\x88\x02\x03\xe8")
            except Exception:  # noqa: BLE001
                pass
            self._raw_writer.close()
        self._pump_task.cancel()

    def get_extra_info(self, name, default=None):
        return self._raw_writer.get_extra_info(name, default)

    # --- leitura de quadros WebSocket -------------------------------------------
    async def _pump(self) -> None:
        buf = bytearray()
        try:
            while True:
                b1, b2 = await self._raw_reader.readexactly(2)
                fin, opcode = b1 & 0x80, b1 & 0x0F
                length = b2 & 0x7F
                if length == 126:
                    length = struct.unpack("!H", await self._raw_reader.readexactly(2))[0]
                elif length == 127:
                    length = struct.unpack("!Q", await self._raw_reader.readexactly(8))[0]
                if length > MAX_MESSAGE:
                    raise ValueError("mensagem WebSocket grande demais")
                mask = await self._raw_reader.readexactly(4) if b2 & 0x80 else b""
                payload = bytearray(await self._raw_reader.readexactly(length))
                if mask:
                    for i in range(length):
                        payload[i] ^= mask[i & 3]
                if opcode == 0x8:
                    break
                if opcode == 0x9:
                    self._raw_writer.write(bytes([0x8A, len(payload)]) + bytes(payload[:125]))
                    continue
                if opcode in (0x0, 0x2):
                    buf += payload
                    if fin:
                        self.reader.feed_data(bytes(buf))
                        buf.clear()
        except (asyncio.IncompleteReadError, ConnectionError, ValueError):
            pass
        except asyncio.CancelledError:
            return
        self.reader.feed_eof()


def _page() -> bytes:
    return resources.files("extrascreen.web").joinpath("index.html").read_bytes()


async def handle_http(reader: PrefixedReader, writer: asyncio.StreamWriter, on_websocket) -> None:
    try:
        head = (await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 10)).decode("latin-1")
    except (asyncio.TimeoutError, asyncio.IncompleteReadError, ValueError):
        writer.close()
        return
    lines = head.split("\r\n")
    parts = lines[0].split(" ")
    path = parts[1] if len(parts) > 1 else "/"
    headers = {}
    for line in lines[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            headers[k.strip().lower()] = v.strip()
    if path.startswith("/ws") and headers.get("upgrade", "").lower() == "websocket":
        key = headers.get("sec-websocket-key", "")
        accept = base64.b64encode(hashlib.sha1((key + WS_GUID).encode()).digest()).decode()
        writer.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
                      "Connection: Upgrade\r\n"
                      f"Sec-WebSocket-Accept: {accept}\r\n\r\n").encode())
        await writer.drain()
        ws = WebSocketStream(reader, writer)
        await on_websocket(ws.reader, ws)
        return
    if path in ("/", "/index.html") or path.startswith("/?"):
        body = _page()
        status, ctype = "200 OK", "text/html; charset=utf-8"
    else:
        body, status, ctype = b"nao encontrado", "404 Not Found", "text/plain"
    writer.write((f"HTTP/1.1 {status}\r\nContent-Type: {ctype}\r\n"
                  f"Content-Length: {len(body)}\r\nCache-Control: no-store\r\n"
                  "Connection: close\r\n\r\n").encode() + body)
    try:
        await writer.drain()
    finally:
        writer.close()
