"""Cabo USB com o app Android: aparelho simulado com as regras do driver do Android."""

import asyncio
import collections
import errno
import os
import struct
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from extrascreen.net import usb  # noqa: E402
from extrascreen.net.server import DisplayServer, ServerOptions  # noqa: E402
from extrascreen.net.usb import UsbAccessoryHost, UsbDevice, UsbInterface, scan_devices  # noqa: E402
from extrascreen.protocol import (  # noqa: E402
    HEADER_SIZE, HeaderType, PingOption, build_disconnect, build_flow_control_ack,
    build_identification, parse_header,
)
from test_session import FakeBackend, free_port  # noqa: E402

MPS = 512


def oserr(code):
    return OSError(code, os.strerror(code))


class FakeTablet:
    """Tablet no barramento: vira acessório como o Android e imita o ``f_accessory``.

    ``acc_read(n)`` segue o driver: pede no máximo 16 KiB, a transferência termina num
    pacote curto ou quando o pedido enche, e o que passar de ``n`` é perdido."""

    def __init__(self, aoa=2):
        self.aoa = aoa
        self.accessory = False
        self.devnum = 8
        self.plugged = True
        self.strings = {}
        self.requests = []
        self.resets = 0
        self.lost = 0
        self.cond = threading.Condition()
        self.out = collections.deque()     # pacotes que o app ainda não leu
        self.want = False                  # há um acc_read esperando
        self.into = collections.deque()    # mensagens do app para o computador

    # --- barramento
    def scan(self):
        if not self.plugged:
            return []
        if self.accessory:
            return [UsbDevice("1-4", 1, self.devnum, 0x18D1, 0x2D00, "SAMSUNG_Android",
                              [UsbInterface(0, 0xFF, 0xFF, 0, "", 0x81, 0x01)])]
        return [UsbDevice("1-4", 1, self.devnum, 0x04E8, 0x6860, "SAMSUNG_Android",
                          [UsbInterface(0, 6, 1, 1, "MTP", 0x81, 0x01),
                           UsbInterface(1, 2, 2, 1)])]

    def open(self, node):
        assert node == f"/dev/bus/usb/001/{self.devnum:03d}"
        return FakeHandle(self)

    def unplug(self):
        with self.cond:
            self.plugged = self.accessory = False
            self.devnum += 1
            self.cond.notify_all()

    # --- lado do Android
    def acc_read(self, n, timeout=5.0):
        n = min(n, 16384)
        room = -(-n // MPS) * MPS
        got = b""
        end = time.monotonic() + timeout
        with self.cond:
            self.want = True
            self.cond.notify_all()
            while len(got) < room:
                while not self.out:
                    if not self.plugged or not self.cond.wait(max(0.0, end - time.monotonic())):
                        self.want = False
                        raise oserr(errno.ENODEV)
                p = self.out.popleft()
                self.cond.notify_all()
                got += p
                if len(p) < MPS:
                    break
            self.want = False
        self.lost += max(0, len(got) - n)
        return got[:n]

    def acc_write(self, data):
        with self.cond:
            self.into.append(bytes(data))
            self.cond.notify_all()


class FakeHandle:
    def __init__(self, tablet):
        self.t = tablet
        self.dev = tablet.devnum

    def _check(self):
        if not self.t.plugged or self.dev != self.t.devnum:
            raise oserr(errno.ENODEV)

    def control(self, rt, req, value=0, index=0, data=b"", length=0, timeout_ms=1000):
        self._check()
        self.t.requests.append(req)
        if req == 51:
            if not self.t.aoa:
                raise oserr(errno.EPIPE)
            return struct.pack("<H", self.t.aoa)
        if req == 52:
            assert data.endswith(b"\0")
            self.t.strings[index] = data[:-1].decode()
        if req == 53:
            self.t.accessory = True
            self.t.devnum += 1
        return b""

    def claim(self, n):
        self._check()

    def release(self, n):
        pass

    def clear_halt(self, ep):
        pass

    def reset(self):
        self.t.resets += 1
        self.t.accessory = False
        self.t.devnum += 1

    def close(self):
        pass

    def bulk_read(self, ep, length, timeout_ms):
        t = self.t
        with t.cond:
            if not t.into:
                t.cond.wait(min(0.1, timeout_ms / 1000))
            self._check()
            if not t.into:
                raise oserr(errno.ETIMEDOUT)
            return t.into.popleft()

    def bulk_write(self, ep, data, timeout_ms):
        t = self.t
        assert len(data) <= 16384
        end = time.monotonic() + timeout_ms / 1000
        for off in range(0, len(data), MPS):
            with t.cond:
                while not (t.want and not t.out):   # NAK até o app pedir dados
                    self._check()
                    left = end - time.monotonic()
                    if left <= 0:
                        raise oserr(errno.ETIMEDOUT)
                    t.cond.wait(min(left, 0.2))
                t.out.append(data[off:off + MPS])
                t.cond.notify_all()
        return len(data)


class FakeApp(threading.Thread):
    """App oficial no modo cabo: identificação vazia + completa, leitura de 128 + dados."""

    def __init__(self, tablet, frames, leave=True, size=(1280, 800), compression=5):
        super().__init__(daemon=True)
        self.t, self.want_frames, self.leave = tablet, frames, leave
        self.size, self.compression = size, compression
        self.frames, self.pings, self.visible, self.disconnect = [], 0, None, None
        self.error = None
        self.start()

    def read_full(self, n):
        data = b""
        while len(data) < n:
            data += self.t.acc_read(n - len(data))
        return data

    def run(self):
        try:
            args = dict(device_name="SM-X210", instance_id="{tablet-1}", compression=self.compression)
            self.t.acc_write(build_identification(*self.size, with_payload=False, **args))
            self.t.acc_write(build_identification(*self.size, **args))
            while len(self.frames) < self.want_frames:
                h = parse_header(self.read_full(HEADER_SIZE))
                if h.type == HeaderType.FRAMEBUFFER:
                    self.frames.append(self.read_full(h.payload_length))
                    self.t.acc_write(build_flow_control_ack())
                elif h.type == HeaderType.VISIBILITY:
                    self.visible = h.i32(8)
                elif h.type == HeaderType.PING:
                    self.pings += 1
                    r = bytearray(HEADER_SIZE)
                    struct.pack_into("<iiiI", r, 0, HeaderType.PING, 0, 0, PingOption.ECHO_REPLY)
                    self.t.acc_write(r)
                elif h.type == HeaderType.DISCONNECT:
                    self.disconnect = h.i32(8)
                    return
                else:
                    raise AssertionError(f"cabeçalho inesperado: {h.type_name()}")
            if self.leave:
                self.t.acc_write(build_disconnect(0))
        except Exception as e:  # noqa: BLE001
            self.error = e

    async def finished(self, timeout=15):
        await asyncio.to_thread(self.join, timeout)
        assert not self.is_alive(), "o app simulado não terminou"


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setattr(usb, "POLL_INTERVAL", 0.05)
    monkeypatch.setattr(usb, "SETTLE_S", 0.05)


async def until(cond, timeout=8.0):
    end = time.monotonic() + timeout
    while not cond():
        assert time.monotonic() < end, "tempo esgotado"
        await asyncio.sleep(0.02)


def scenario(body, tablet=None, **options):
    tablet = tablet or FakeTablet()
    backend = FakeBackend()
    events = []

    async def main():
        opts = dict(port=free_port(), bind="127.0.0.1", fps=30, encoder="x264",
                    reconnect_grace_s=0.3)
        opts.update(options)
        srv = DisplayServer(ServerOptions(**opts), lambda: backend,
                            notify=lambda e, d: events.append((e, d)))
        await srv.start()
        host = UsbAccessoryHost("meu-pc", srv.run_usb_session, scan=tablet.scan, opener=tablet.open)
        host.start()
        try:
            await body(tablet, host, srv, backend)
        finally:
            await srv.stop()
            await host.stop()
    asyncio.run(main())
    return tablet, backend, events


def test_handshake_and_session():
    """O aparelho vira acessório com os textos do filtro do app e recebe vídeo íntegro."""
    async def body(t, host, srv, backend):
        await until(lambda: host.links)
        assert host.status()[0]["state"] == "ready"
        app = FakeApp(t, frames=25)
        await app.finished()
        assert app.error is None
        assert app.visible == 1 and len(app.frames) == 25
        assert all(f.startswith((b"\0\0\0\1", b"\0\0\1")) for f in app.frames)
        await until(lambda: not srv.sessions)
    t, backend, events = scenario(body)
    assert t.strings[0] == "datronicsoft" and t.strings[1] == "spacedesk" and t.strings[3] == "1.0"
    assert t.strings[2] == "meu-pc (spacedesk)"
    assert t.requests[0] == 51 and t.requests[-1] == 53
    assert t.lost == 0                               # nada descartado pelo driver
    assert len(backend.created) == 1
    info = next(d for e, d in events if e == "client-connected")
    assert info.link == "usb" and info.device_name == "SM-X210"
    assert info.instance_id in ("{tablet-1}", "")    # "" depois da saída voluntária


def test_large_frames():
    """Quadros JPEG maiores que o buffer de 16 KiB do driver chegam inteiros."""
    async def body(t, host, srv, backend):
        await until(lambda: host.links)
        app = FakeApp(t, frames=12, compression=3)
        await app.finished()
        assert app.error is None
        assert all(f[:2] == b"\xff\xd8" and f[-2:] == b"\xff\xd9" for f in app.frames)
        assert max(map(len, app.frames)) > 16384
    t, *_ = scenario(body, codec="mjpeg", quality=100, resolution="1440p")
    assert t.lost == 0


def test_app_reopened_with_cable_connected():
    """Fechar e abrir o app com o cabo ligado cria outra sessão, sem novo pedido AOA."""
    async def body(t, host, srv, backend):
        await until(lambda: host.links)
        for _ in range(2):
            app = FakeApp(t, frames=5)
            await app.finished()
            assert app.error is None and len(app.frames) == 5
            await until(lambda: not srv.sessions)
        assert t.requests.count(53) == 1
    scenario(body)


def test_app_killed_then_reopened(monkeypatch):
    """App morto sem DISCONNECT: a nova identificação substitui a sessão anterior."""
    monkeypatch.setattr(usb, "WRITE_TIMEOUT_MS", 600)

    async def body(t, host, srv, backend):
        await until(lambda: host.links)
        await FakeApp(t, frames=5, leave=False).finished()
        await until(lambda: not srv.sessions, 10)    # o envio sem leitor encerra a sessão
        app = FakeApp(t, frames=5)
        await app.finished()
        assert app.error is None and len(app.frames) == 5
        assert len(host.links) == 1
    scenario(body)


def test_app_restarts_during_session():
    async def body(t, host, srv, backend):
        await until(lambda: host.links)
        await FakeApp(t, frames=5, leave=False).finished()
        app = FakeApp(t, frames=8)
        await app.finished()
        assert app.error is None and len(app.frames) == 8
        await until(lambda: not srv.sessions)
    scenario(body, reconnect_grace_s=5)


def test_server_disconnect_reaches_app():
    async def body(t, host, srv, backend):
        await until(lambda: host.links)
        app = FakeApp(t, frames=10_000)
        await until(lambda: len(app.frames) > 3)
        await next(iter(srv.sessions.values())).close(0, keep_display=False)
        await app.finished()
        assert app.error is None and app.disconnect == 0
    scenario(body)


def test_unplug_and_replug():
    async def body(t, host, srv, backend):
        await until(lambda: host.links)
        app = FakeApp(t, frames=10_000)
        await until(lambda: len(app.frames) > 3)
        t.unplug()
        await until(lambda: not srv.sessions and not host.links)
        t.plugged = True
        await until(lambda: host.links)
        app = FakeApp(t, frames=5)
        await app.finished()
        assert app.error is None
    scenario(body)


def test_stop_returns_device_to_normal_mode():
    async def body(t, host, srv, backend):
        await until(lambda: host.links)
    t, *_ = scenario(body)
    assert t.resets == 1 and not t.accessory


def test_device_without_aoa_is_left_alone():
    async def body(t, host, srv, backend):
        await asyncio.sleep(0.6)
        assert t.requests == [51] and not host.links and host.status() == []
    scenario(body, FakeTablet(aoa=0))


def test_gives_up_when_accessory_mode_does_not_stick():
    """Aparelho que volta sozinho ao modo normal não pode entrar em ciclo infinito."""
    async def body(t, host, srv, backend):
        for _ in range(usb.MAX_ATTEMPTS):
            await until(lambda: host.links)
            t.accessory = False
            t.devnum += 1
            await until(lambda: not host.links)
        await until(lambda: host.status() and host.status()[0]["state"] == "error")
        await asyncio.sleep(0.4)
        assert t.requests.count(53) == usb.MAX_ATTEMPTS
    scenario(body)


def test_permission_error_is_reported():
    async def body(t, host, srv, backend):
        def denied(node):
            raise oserr(errno.EACCES)
        host._open = denied
        await until(lambda: host.status() and "permissão" in host.status()[0]["detail"])
    scenario(body)


def dev(vid, pid, *kinds):
    return UsbDevice("1-1", 1, 2, vid, pid, "", [UsbInterface(i, *k) for i, k in enumerate(kinds)])


def test_which_devices_are_asked():
    assert dev(0x04E8, 0x6860, (6, 1, 1), (2, 2, 1)).is_android      # Samsung em MTP
    assert dev(0x18D1, 0x4EE7, (0xFF, 0x42, 1)).is_android           # só depuração USB
    assert dev(0x04E8, 0x685C, (0xFF, 0xFF, 0, "MTP")).is_android
    assert not dev(0x05AC, 0x12A8, (6, 1, 1)).is_android             # iPhone
    assert not dev(0x04E8, 0x6864, (0xE0, 1, 3), (0xFF, 0x42, 1)).is_android  # ancoragem
    assert not dev(0x27C6, 0x530C, (0xFF, 0, 0)).is_android          # leitor de digitais
    assert not dev(0x3151, 0x2631, (3, 1, 1)).is_android             # teclado/mouse
    assert dev(0x18D1, 0x2D01).is_accessory and not dev(0x18D1, 0x2D01).is_android


def test_scan_sysfs(tmp_path):
    def put(path, **files):
        path.mkdir(parents=True)
        for k, v in files.items():
            (path / k).write_text(v + "\n")
    put(tmp_path / "usb1", busnum="1")
    put(tmp_path / "1-4", busnum="1", devnum="9", idVendor="18d1", idProduct="2d00", product="SM")
    itf = tmp_path / "1-4" / "1-4:1.0"
    put(itf, bInterfaceNumber="00", bInterfaceClass="ff", bInterfaceSubClass="ff",
        bInterfaceProtocol="00")
    put(itf / "ep_81", bEndpointAddress="81", type="Bulk")
    put(itf / "ep_02", bEndpointAddress="02", type="Bulk")
    (d,) = scan_devices(str(tmp_path))
    assert d.is_accessory and d.node == "/dev/bus/usb/001/009"
    assert (d.interfaces[0].bulk_in, d.interfaces[0].bulk_out) == (0x81, 0x02)
