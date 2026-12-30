"""Monitor virtual nativo do GNOME (Wayland) via D-Bus do Mutter.

``org.gnome.Mutter.ScreenCast.Session.RecordVirtual`` cria um monitor que só
existe em software: o GNOME o trata como uma tela real (Configurações > Telas,
arrastar janelas) e entrega a imagem por um nó PipeWire. O tamanho do
monitor é o tamanho negociado pelo consumidor do stream (``pipewiresrc``).
A sessão RemoteDesktop vinculada recebe toque, mouse e teclado do cliente.
Não precisa de root, módulo de kernel nem reinício.
"""

from __future__ import annotations

import asyncio
import logging
import os
import threading
import time

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

from .. import glib_loop  # noqa: E402
from ..i18n import N_, tr  # noqa: E402
from .base import Backend, Display, DisplayError, session_type  # noqa: E402

log = logging.getLogger(__name__)

SC_BUS = "org.gnome.Mutter.ScreenCast"
SC_PATH = "/org/gnome/Mutter/ScreenCast"
RD_BUS = "org.gnome.Mutter.RemoteDesktop"
RD_PATH = "/org/gnome/Mutter/RemoteDesktop"
CURSOR_EMBEDDED = 1


def _bus() -> Gio.DBusConnection:
    return Gio.bus_get_sync(Gio.BusType.SESSION, None)


def _call(bus, name, path, iface, method, params=None, reply="()", timeout=10000):
    return bus.call_sync(name, path, iface, method, params,
                         GLib.VariantType.new(reply), Gio.DBusCallFlags.NONE, timeout, None)


class MutterSession:
    """Par RemoteDesktop + ScreenCast com um stream virtual."""

    def __init__(self):
        self.bus = _bus()
        self.rd_path = ""
        self.sc_path = ""
        self.stream_path = ""
        self.node_id: int | None = None
        self._node_event = threading.Event()
        self._sub = None
        self.closed_by_mutter = False
        self._stopping = False
        self._last_err = 0.0

    def start(self, timeout: float = 10.0, monitor: str | None = None) -> int:
        glib_loop.ensure_running()
        self.rd_path = _call(self.bus, RD_BUS, RD_PATH, "org.gnome.Mutter.RemoteDesktop",
                             "CreateSession", None, "(o)").unpack()[0]
        session_id = self._rd_prop("SessionId")
        opts = GLib.Variant("(a{sv})", ({"remote-desktop-session-id": GLib.Variant("s", session_id),
                                         "disable-animations": GLib.Variant("b", False)},))
        self.sc_path = _call(self.bus, SC_BUS, SC_PATH, "org.gnome.Mutter.ScreenCast",
                             "CreateSession", opts, "(o)").unpack()[0]
        props = {"cursor-mode": GLib.Variant("u", CURSOR_EMBEDDED)}
        if monitor is None:
            props["is-platform"] = GLib.Variant("b", True)
            self.stream_path = _call(self.bus, SC_BUS, self.sc_path,
                                     "org.gnome.Mutter.ScreenCast.Session", "RecordVirtual",
                                     GLib.Variant("(a{sv})", (props,)), "(o)").unpack()[0]
        else:
            self.stream_path = _call(self.bus, SC_BUS, self.sc_path,
                                     "org.gnome.Mutter.ScreenCast.Session", "RecordMonitor",
                                     GLib.Variant("(sa{sv})", (monitor, props)), "(o)").unpack()[0]
        self._sub = self.bus.signal_subscribe(
            SC_BUS, "org.gnome.Mutter.ScreenCast.Stream", "PipeWireStreamAdded",
            self.stream_path, None, Gio.DBusSignalFlags.NONE, self._on_node, None)
        self.bus.signal_subscribe(
            RD_BUS, "org.gnome.Mutter.RemoteDesktop.Session", "Closed", self.rd_path, None,
            Gio.DBusSignalFlags.NONE, self._on_closed, None)
        _call(self.bus, RD_BUS, self.rd_path, "org.gnome.Mutter.RemoteDesktop.Session", "Start")
        if not self._node_event.wait(timeout):
            self.stop()
            raise DisplayError(tr("o GNOME não entregou o stream do monitor virtual"))
        return self.node_id

    def _rd_prop(self, name: str):
        v = _call(self.bus, RD_BUS, self.rd_path, "org.freedesktop.DBus.Properties", "Get",
                  GLib.Variant("(ss)", ("org.gnome.Mutter.RemoteDesktop.Session", name)), "(v)")
        return v.unpack()[0]

    def _on_node(self, _conn, _sender, _path, _iface, _signal, params, _data):
        self.node_id = params.unpack()[0]
        self._node_event.set()

    def _on_closed(self, *_args):
        if self._stopping:
            return
        self.closed_by_mutter = True
        log.warning("o GNOME encerrou a sessão do monitor virtual")

    def stop(self) -> None:
        self._stopping = True
        if self.rd_path:
            try:
                _call(self.bus, RD_BUS, self.rd_path, "org.gnome.Mutter.RemoteDesktop.Session", "Stop")
            except GLib.Error as e:
                log.debug("Stop: %s", e.message)
            self.rd_path = ""

    # --- entrada (coordenadas relativas ao monitor virtual) -----------------
    def _rd(self, method: str, sig: str, *args) -> None:
        if not self.rd_path:
            return
        self.bus.call(RD_BUS, self.rd_path, "org.gnome.Mutter.RemoteDesktop.Session", method,
                      GLib.Variant(sig, args), None, Gio.DBusCallFlags.NONE, 2000, None,
                      self._rd_done, method)

    def _rd_done(self, bus, result, method) -> None:
        try:
            bus.call_finish(result)
        except GLib.Error as e:
            now = time.monotonic()
            if now - self._last_err >= 5.0:   # um aviso a cada 5 s, no máximo
                self._last_err = now
                log.warning("o GNOME recusou %s: %s", method, e.message)

    def pointer_move(self, x: float, y: float) -> None:
        self._rd("NotifyPointerMotionAbsolute", "(sdd)", self.stream_path, x, y)

    def pointer_button(self, button: int, pressed: bool) -> None:
        self._rd("NotifyPointerButton", "(ib)", button, pressed)

    def pointer_axis(self, dx: float, dy: float, flags: int = 0) -> None:
        self._rd("NotifyPointerAxis", "(ddu)", dx, dy, flags)

    def touch_down(self, slot: int, x: float, y: float) -> None:
        self._rd("NotifyTouchDown", "(sudd)", self.stream_path, slot, x, y)

    def touch_motion(self, slot: int, x: float, y: float) -> None:
        self._rd("NotifyTouchMotion", "(sudd)", self.stream_path, slot, x, y)

    def touch_up(self, slot: int) -> None:
        self._rd("NotifyTouchUp", "(u)", slot)

    def key(self, evdev_code: int, pressed: bool) -> None:
        self._rd("NotifyKeyboardKeycode", "(ub)", evdev_code, pressed)

    def keysym(self, keysym: int, pressed: bool) -> None:
        self._rd("NotifyKeyboardKeysym", "(ub)", keysym, pressed)


class MutterVirtualBackend(Backend):
    name = "mutter-virtual"
    kind = "extend"
    description = N_("Monitor virtual do GNOME (Wayland)")

    def probe(self) -> tuple[bool, str]:
        if session_type() != "wayland":
            return False, tr("requer sessão Wayland do GNOME")
        if "GNOME" not in os.environ.get("XDG_CURRENT_DESKTOP", "").upper():
            return False, tr("requer o GNOME (Mutter)")
        try:
            v = _call(_bus(), SC_BUS, SC_PATH, "org.freedesktop.DBus.Properties", "Get",
                      GLib.Variant("(ss)", ("org.gnome.Mutter.ScreenCast", "Version")), "(v)")
            if v.unpack()[0] < 2:
                return False, tr("versão da API ScreenCast do Mutter muito antiga")
        except GLib.Error as e:
            return False, tr("API ScreenCast do Mutter indisponível: {erro}", erro=e.message)
        return True, "ok"

    async def create(self, width: int, height: int, label: str, fps: int) -> Display:
        sess = MutterSession()
        node = await asyncio.to_thread(sess.start)
        log.info("monitor virtual do GNOME criado (nó PipeWire %d) para %s", node, label)
        source = (f"pipewiresrc path={node} do-timestamp=true keepalive-time=1000 resend-last=true ! "
                  f"video/x-raw,width={width},height={height},max-framerate={fps}/1")
        return Display(name=f"Virtual-{node}", x=0, y=0, width=width, height=height,
                       source=source, kind="extend", letterbox=False, backend=self,
                       extra={"fps": fps, "session": sess, "label": label,
                              "single_use": True})

    async def release(self, display: Display) -> None:
        sess: MutterSession = display.extra.get("session")
        if sess:
            await asyncio.to_thread(sess.stop)
            log.info("monitor virtual %s removido", display.name)

    async def resize(self, display: Display, width: int, height: int) -> Display:
        # o tamanho do monitor virtual acompanha a renegociação do stream
        await self.release(display)
        return await self.create(width, height, display.extra.get("label", ""),
                                 display.extra.get("fps", 60))


def mutter_monitors() -> list[dict]:
    """Monitores lógicos do GNOME: conector, posição, tamanho e se é o principal."""
    st = _call(_bus(), "org.gnome.Mutter.DisplayConfig", "/org/gnome/Mutter/DisplayConfig",
               "org.gnome.Mutter.DisplayConfig", "GetCurrentState", None,
               "(ua((ssss)a(siiddada{sv})a{sv})a(iiduba(ssss)a{sv})a{sv})").unpack()
    _serial, monitors, logical, _props = st
    modes = {}
    for (spec, mlist, _p) in monitors:
        for (_id, w, h, _rate, _scale, _scales, mprops) in mlist:
            if mprops.get("is-current"):
                modes[spec[0]] = (w, h)
    result = []
    for (x, y, scale, _transform, primary, specs, _p) in logical:
        for spec in specs:
            w, h = modes.get(spec[0], (0, 0))
            result.append({"name": spec[0], "x": x, "y": y, "width": w, "height": h,
                           "primary": bool(primary), "scale": scale})
    return result


class MutterMirrorBackend(Backend):
    name = "mutter-mirror"
    kind = "mirror"
    description = N_("Espelhar um monitor (GNOME Wayland)")

    def __init__(self, monitor: str = ""):
        self.monitor = monitor

    def probe(self) -> tuple[bool, str]:
        ok, why = MutterVirtualBackend().probe()
        return ok, why

    async def create(self, width: int, height: int, label: str, fps: int) -> Display:
        mons = await asyncio.to_thread(mutter_monitors)
        if not mons:
            raise DisplayError(tr("o GNOME não informou nenhum monitor"))
        mon = next((m for m in mons if m["name"] == self.monitor), None) \
            or next((m for m in mons if m["primary"]), mons[0])
        sess = MutterSession()
        node = await asyncio.to_thread(sess.start, 10.0, mon["name"])
        log.info("espelhando %s (nó PipeWire %d) para %s", mon["name"], node, label)
        source = (f"pipewiresrc path={node} do-timestamp=true keepalive-time=1000 resend-last=true ! "
                  f"video/x-raw,max-framerate={fps}/1")
        return Display(name=mon["name"], x=0, y=0, width=mon["width"] or width,
                       height=mon["height"] or height, source=source, kind="mirror",
                       letterbox=True, backend=self,
                       extra={"fps": fps, "session": sess, "label": label,
                              "single_use": True})

    async def release(self, display: Display) -> None:
        sess = display.extra.get("session")
        if sess:
            await asyncio.to_thread(sess.stop)
