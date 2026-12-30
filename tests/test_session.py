"""Sessão completa servidor <-> cliente de teste, com fonte de vídeo sintética."""

import asyncio
import socket
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fake_client import session as fake_session  # noqa: E402
from extrascreen.display.base import Backend, Display  # noqa: E402
from extrascreen.input.router import map_point  # noqa: E402
from extrascreen.net.discovery import start_discovery  # noqa: E402
from extrascreen.net.netutil import is_allowed_peer  # noqa: E402
from extrascreen.net.server import DisplayServer, ServerOptions  # noqa: E402
from extrascreen.protocol import DISCOVERY_QUERY, parse_announce  # noqa: E402


class FakeBackend(Backend):
    name = "teste"
    kind = "extend"

    def __init__(self):
        self.created = []
        self.released = []

    def probe(self):
        return True, "ok"

    async def create(self, width, height, label, fps):
        d = Display(name=f"teste-{len(self.created)}", x=0, y=0, width=width, height=height,
                    source="videotestsrc is-live=true pattern=smpte", kind="extend",
                    letterbox=False, backend=self, extra={"fps": fps})
        self.created.append(d)
        return d

    async def release(self, display):
        self.released.append(display.name)


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


@pytest.fixture
def backend():
    return FakeBackend()


def run(coro):
    return asyncio.run(coro)


def test_full_session(backend):
    async def main():
        port = free_port()
        srv = DisplayServer(ServerOptions(port=port, bind="127.0.0.1", fps=30, encoder="x264",
                                          reconnect_grace_s=0.5), lambda: backend)
        await srv.start()
        try:
            r = await fake_session("127.0.0.1", port, 640, 360, frames=30)
        finally:
            await asyncio.sleep(0.3)
            await srv.stop()
        return r
    r = run(main())
    assert r["visibility"] == 1
    assert r["frames"] == 30
    assert r["first_nals"][-1] == 5 and 7 in r["first_nals"] and 8 in r["first_nals"]
    assert r["slices"] == {1}
    assert r["sizes"] == {(640, 360)}
    assert backend.created and backend.released  # tela liberada após o fim do prazo


def test_flow_control_limits_inflight(backend):
    """Depois que o cliente para de confirmar, o servidor não envia mais que
    max_inflight quadros (antes do prazo de travamento de 3 s)."""
    async def main():
        port = free_port()
        srv = DisplayServer(ServerOptions(port=port, bind="127.0.0.1", fps=30, encoder="x264",
                                          max_inflight=2), lambda: backend)  # janela de teste
        await srv.start()
        try:
            r = await fake_session("127.0.0.1", port, 320, 240, frames=10, ack=1, timeout=2.5)
        finally:
            await srv.stop()
        return r
    r = run(main())
    assert r["frames"] == 1 + 2  # 1 confirmado + janela de 2 sem confirmação


def test_reconnect_reuses_display(backend):
    async def main():
        port = free_port()
        srv = DisplayServer(ServerOptions(port=port, bind="127.0.0.1", fps=30, encoder="x264",
                                          reconnect_grace_s=5), lambda: backend)
        await srv.start()
        try:
            await fake_session("127.0.0.1", port, 320, 240, frames=5)
            await asyncio.sleep(0.3)
            await fake_session("127.0.0.1", port, 320, 240, frames=5)
            await asyncio.sleep(0.3)
        finally:
            await srv.stop()
    run(main())
    assert len(backend.created) == 1  # a mesma tela foi reaproveitada na reconexão


def test_discovery_reply():
    async def main():
        port = free_port()
        transport, _ = await start_discovery("pc-teste", port=port, bind="127.0.0.1")
        loop = asyncio.get_running_loop()
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setblocking(False)
        s.sendto(DISCOVERY_QUERY, ("127.0.0.1", port))
        data = await asyncio.wait_for(loop.sock_recv(s, 1024), 2)
        s.close()
        transport.close()
        return parse_announce(data)
    info = run(main())
    assert info["name"] == "pc-teste" and info["ip"] == "127.0.0.1"


def test_peer_policy():
    assert is_allowed_peer("192.168.0.20")
    assert is_allowed_peer("172.20.10.1")
    assert is_allowed_peer("127.0.0.1")
    assert not is_allowed_peer("8.8.8.8")
    assert is_allowed_peer("8.8.8.8", allow_public=True)


class _S:
    def __init__(self, d, ow, oh):
        self.display, self.out_width, self.out_height = d, ow, oh


def test_map_point_letterbox():
    d = Display("m", 1920, 0, 1920, 1080, "", letterbox=True)
    s = _S(d, 1792, 828)
    # centro do cliente -> centro do monitor
    x, y, inside = map_point(s, 896, 414, 1792, 828)
    assert abs(x - 960) < 2 and abs(y - 540) < 2 and inside
    # borda preta lateral fica fora da imagem
    _, _, inside = map_point(s, 5, 414, 1792, 828)
    assert not inside


def test_mjpeg_session(backend):
    """MJPEG em faixas: o 1º quadro cobre a tela toda; depois só faixas que mudaram."""
    orig_create = backend.create

    async def moving(width, height, label, fps):
        d = await orig_create(width, height, label, fps)
        d.source = "videotestsrc is-live=true pattern=ball"
        return d
    backend.create = moving

    async def main():
        port = free_port()
        srv = DisplayServer(ServerOptions(port=port, bind="127.0.0.1", fps=30, encoder="x264",
                                          codec="mjpeg"), lambda: backend)
        await srv.start()
        try:
            return await fake_session("127.0.0.1", port, 640, 360, frames=10, compression=3)
        finally:
            await srv.stop()
    r = run(main())
    assert r["frames"] == 10 and r["sizes"] == {(640, 360)}
    first = sorted(r["strips"][:4])
    assert first[0][0] == 0 and first[-1][1] == 360            # 1º quadro: tela inteira
    assert all(a[1] == b[0] for a, b in zip(first, first[1:]))  # faixas contíguas


def test_stop_with_active_client(backend):
    """stop() não pode travar com um cliente conectado (wait_closed do Python 3.12)."""
    async def main():
        port = free_port()
        srv = DisplayServer(ServerOptions(port=port, bind="127.0.0.1", fps=30, encoder="x264"),
                            lambda: backend)
        await srv.start()
        client = asyncio.create_task(fake_session("127.0.0.1", port, 320, 240, frames=10_000,
                                                  timeout=20))
        await asyncio.sleep(1.5)
        t0 = asyncio.get_running_loop().time()
        await asyncio.wait_for(srv.stop(), 5)
        elapsed = asyncio.get_running_loop().time() - t0
        r = await asyncio.wait_for(client, 5)
        return elapsed, r
    elapsed, r = run(main())
    assert elapsed < 4
    assert r["disconnect"] == 0 or r["frames"] > 0


def test_codec_choice(monkeypatch):
    """Sem encoder H.264 (Ubuntu sem plugins-ugly) o servidor cai para MJPEG."""
    from extrascreen.net import server as srv_mod
    monkeypatch.setattr(srv_mod, "available_encoders", lambda: [])
    assert srv_mod.choose_codec("auto", True) == "mjpeg"
    monkeypatch.setattr(srv_mod, "available_encoders", lambda: ["x264"])
    assert srv_mod.choose_codec("auto", True) == "h264"
    assert srv_mod.choose_codec("auto", False) == "mjpeg"
    assert srv_mod.choose_codec("mjpeg", True) == "mjpeg"
    assert srv_mod.choose_codec("auto", False, force_h264=True) == "h264"   # app pediu JPEG
    assert srv_mod.choose_codec("auto", True, force_h264=True, mjpeg_only=True) == "mjpeg"


def test_resolution_presets():
    from extrascreen.net.server import output_size
    o = ServerOptions()
    assert output_size(1792, 828, o) == (1792, 828)                 # auto = do aparelho
    o.resolution = "720p"
    assert output_size(1792, 828, o) == (1558, 720)                 # mantém 19,5:9
    o.resolution = "1080p"
    assert output_size(1792, 828, o) == (2336, 1080)
    assert output_size(828, 1792, o) == (1080, 2336)                # retrato
    assert output_size(2732, 2048, o) == (1440, 1080)               # iPad 4:3
    o.resolution = "2160p"
    w, h = output_size(1792, 828, o)
    assert w <= 4096 and w * h <= 4096 * 2304 and w % 2 == 0 and h % 2 == 0


def test_set_region_rewrites_capture_area():
    d = Display("HDMI-2", 1920, 0, 1792, 828,
                "ximagesrc startx=1920 starty=0 endx=3711 endy=827 use-damage=false ! video/x-raw")
    d.set_region(4480, 0, 1792, 828)
    assert "startx=4480 starty=0 endx=6271 endy=827" in d.source
    assert (d.x, d.y) == (4480, 0)


def test_display_moved_restarts_capture(backend):
    """Se a tela mudar de lugar no desktop, a captura passa a ler a posição nova."""
    moved = {"on": False}

    def geometry(display):
        return (500, 40, display.width, display.height) if moved["on"] else \
            (display.x, display.y, display.width, display.height)
    backend.current_geometry = geometry

    async def main():
        port = free_port()
        srv = DisplayServer(ServerOptions(port=port, bind="127.0.0.1", fps=30, encoder="x264"),
                            lambda: backend)
        await srv.start()
        task = asyncio.create_task(fake_session("127.0.0.1", port, 320, 240, frames=10_000,
                                                timeout=4))
        await asyncio.sleep(1.0)
        moved["on"] = True
        await asyncio.sleep(2.0)
        sess = next(iter(srv.sessions.values()))
        region = (sess.display.x, sess.display.y)
        await srv.stop()
        r = await task
        return region, r
    region, r = run(main())
    assert region == (500, 40)
    assert r["frames"] > 10


def test_cleanup_stale_without_state(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    from extrascreen.display.x11_forced import cleanup_stale
    assert cleanup_stale() == []


def test_adaptive_window_wifi_like_delay(backend):
    """Confirmações atrasadas (Wi-Fi) fazem a janela automática subir para 2+."""
    async def main():
        port = free_port()
        srv = DisplayServer(ServerOptions(port=port, bind="127.0.0.1", fps=30, encoder="x264"),
                            lambda: backend)
        await srv.start()
        task = asyncio.create_task(fake_session("127.0.0.1", port, 320, 240, frames=10_000,
                                                timeout=4, ack_delay_ms=60))
        await asyncio.sleep(3)
        sess = next(iter(srv.sessions.values()))
        w = sess.window()
        await srv.stop()
        await task
        return w
    assert run(main()) >= 2


class SingleUseBackend(FakeBackend):
    """Como o monitor virtual do GNOME: some quando o vídeo para."""

    async def create(self, width, height, label, fps):
        d = await super().create(width, height, label, fps)
        d.extra["single_use"] = True
        return d


def test_wayland_display_recreated_after_stream_error():
    backend = SingleUseBackend()

    async def main():
        port = free_port()
        srv = DisplayServer(ServerOptions(port=port, bind="127.0.0.1", fps=30, encoder="x264"),
                            lambda: backend)
        await srv.start()
        task = asyncio.create_task(fake_session("127.0.0.1", port, 320, 240, frames=10_000,
                                                timeout=3))
        await asyncio.sleep(1.0)
        sess = next(iter(srv.sessions.values()))
        sess._on_stream_error("stream error: target not found")
        await asyncio.sleep(1.5)
        name = sess.display.name
        await srv.stop()
        r = await task
        return name, r
    name, r = run(main())
    assert name == "teste-1"                 # monitor novo no lugar do descartado
    assert "teste-0" in backend.released
    assert r["frames"] > 30                  # o vídeo continuou


def test_wayland_display_not_reserved():
    backend = SingleUseBackend()

    async def main():
        port = free_port()
        srv = DisplayServer(ServerOptions(port=port, bind="127.0.0.1", fps=30, encoder="x264",
                                          reconnect_grace_s=5), lambda: backend)
        await srv.start()
        try:
            await fake_session("127.0.0.1", port, 320, 240, frames=5)
            await asyncio.sleep(0.3)
            released_before = list(backend.released)
            await fake_session("127.0.0.1", port, 320, 240, frames=5)
            await asyncio.sleep(0.3)
        finally:
            await srv.stop()
        return released_before
    released_before = run(main())
    assert released_before == ["teste-0"]    # liberada na hora, sem reserva inútil
    assert len(backend.created) == 2


def test_mutter_touch_argument_order():
    """O Mutter espera NotifyTouchDown/Motion(s stream, u slot, d x, d y)."""
    from extrascreen.display.mutter_virtual import MutterSession
    s = MutterSession.__new__(MutterSession)
    s.stream_path = "/org/gnome/Mutter/ScreenCast/Stream/u1"
    calls = []
    s._rd = lambda method, sig, *args: calls.append((method, sig, args))
    s.touch_down(2, 10.0, 20.0)
    s.touch_motion(2, 11.0, 21.0)
    s.touch_up(2)
    from gi.repository import GLib
    for method, sig, args in calls:
        GLib.Variant(sig, args)              # tipos coerentes com a assinatura
    assert calls[0] == ("NotifyTouchDown", "(sudd)", (s.stream_path, 2, 10.0, 20.0))
    assert calls[1] == ("NotifyTouchMotion", "(sudd)", (s.stream_path, 2, 11.0, 21.0))
    assert calls[2] == ("NotifyTouchUp", "(u)", (2,))


def test_second_instance_keeps_screen_of_running_one(monkeypatch, tmp_path):
    """Abrir outro ExtraScreen não pode remover a tela de um que ainda está em uso."""
    import json
    import subprocess
    import sys
    from extrascreen.display import x11_forced as x
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    cleaned = []
    monkeypatch.setattr(x.X11ForcedConnectorBackend, "_cleanup",
                        lambda _s, _sysfs, out, *_a: cleaned.append(out))
    other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", "extrascreen"])
    try:
        x._save_state("HDMI-9", {"sysfs": "card9-HDMI-A-9", "mode": "m", "layout": [], "pid": other.pid})
        assert x.cleanup_stale() == [] and cleaned == []
        assert "HDMI-9" in json.loads(x._state_file().read_text())
    finally:
        other.kill()
        other.wait()
    assert x.cleanup_stale() == ["HDMI-9"] and cleaned == ["HDMI-9"]
    assert not x._state_file().exists()
