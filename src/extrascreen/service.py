"""Serviço em segundo plano (``extrascreen-server --service``) com API D-Bus.

A interface gráfica e o applet conversam com este processo pelo barramento de
sessão (``br.extrascreen.Server1``). O servidor de vídeo roda no laço asyncio
da thread principal; o D-Bus é atendido pelo laço GLib em outra thread.
"""

from __future__ import annotations

import asyncio
import collections
import json
import logging
import signal
import socket
import time
import uuid

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

from . import __version__, glib_loop  # noqa: E402
from .config import Config  # noqa: E402
from .display import registry  # noqa: E402
from .display.base import desktop_name, session_type  # noqa: E402
from .i18n import N_, set_language, tr, variants  # noqa: E402
from .net.discovery import start_discovery  # noqa: E402
from .net.netutil import local_ipv4_addresses  # noqa: E402
from .net.server import ClientInfo, DisplayServer, ServerOptions  # noqa: E402
from .net.usb import UsbAccessoryHost  # noqa: E402

log = logging.getLogger("extrascreen.service")

BUS_NAME = "br.extrascreen.Server1"
OBJ_PATH = "/br/extrascreen/Server1"
IFACE_XML = """
<node>
  <interface name="br.extrascreen.Server1">
    <method name="Start"><arg type="b" direction="out"/><arg type="s" direction="out"/></method>
    <method name="Stop"/>
    <method name="GetStatus"><arg type="s" direction="out"/></method>
    <method name="GetConfig"><arg type="s" direction="out"/></method>
    <method name="SetConfig"><arg name="json" type="s" direction="in"/><arg type="s" direction="out"/></method>
    <method name="DisconnectClient"><arg name="session_id" type="u" direction="in"/></method>
    <method name="AnswerApproval"><arg name="id" type="s" direction="in"/>
      <arg name="allow" type="b" direction="in"/><arg name="remember" type="b" direction="in"/></method>
    <method name="ForgetDevice"><arg name="instance_id" type="s" direction="in"/></method>
    <method name="GetLog"><arg type="s" direction="out"/></method>
    <method name="ListBackends"><arg type="s" direction="out"/></method>
    <method name="ListMonitors"><arg type="s" direction="out"/></method>
    <method name="OpenFirewall"><arg type="s" direction="out"/></method>
    <method name="RefreshCodecs"><arg type="s" direction="out"/></method>
    <method name="Quit"/>
    <signal name="StatusChanged"><arg name="status" type="s"/></signal>
    <signal name="ApprovalRequested"><arg name="id" type="s"/><arg name="info" type="s"/></signal>
    <signal name="LogMessage"><arg name="level" type="s"/><arg name="message" type="s"/></signal>
  </interface>
</node>
"""

# trechos que identificam o erro -> orientação mostrada na janela
HINTS = [
    (["in use"],
     N_("A porta 28252 já está em uso por outro programa (outro ExtraScreen ou servidor "
        "spacedesk). Feche-o e clique em Ligar; se não souber qual é, reinicie o computador.")),
    ([N_("helper de privilégio não instalado (instale o pacote .deb) ou sudo sem senha indisponível"),
      N_("helper falhou ({codigo}): {erro}")],
     N_("A tela estendida no X11 precisa do componente privilegiado do pacote .deb. "
        "Reinstale o ExtraScreen ou use o modo Espelhar.")),
    ([N_("nenhum conector de vídeo livre na GPU principal"),
      N_("não há conector de vídeo livre para criar outra tela")],
     N_("Não há saída de vídeo livre para criar a tela estendida. Use o modo Espelhar "
        "ou entre na sessão 'Ubuntu' (Wayland), que cria monitores virtuais sem hardware.")),
    ([N_("nenhum encoder H.264 disponível (instale gstreamer1.0-plugins-ugly)")],
     N_("Instale os codecs: sudo apt install gstreamer1.0-plugins-ugly gstreamer1.0-vaapi")),
]


def hint_for(message: str) -> str:
    m = message.lower()
    for keys, text in HINTS:
        for key in keys:
            # a mensagem pode ter sido criada em outro idioma; campos {…} ficam de fora
            if any(v.split("{")[0].lower() in m for v in variants(key)):
                return tr(text)
    return ""


class _BusLogHandler(logging.Handler):
    def __init__(self, service: "Service"):
        super().__init__(logging.INFO)
        self.service = service

    def emit(self, record):
        try:
            # na interface, no idioma escolhido; o journal fica em português
            msg = tr(str(record.msg))
            msg = msg % record.args if record.args else msg
        except Exception:  # noqa: BLE001
            return
        self.service.add_log(record.levelname, msg)


class Service:
    def __init__(self):
        self.cfg = Config.load()
        set_language(self.cfg.language)
        self.loop: asyncio.AbstractEventLoop | None = None
        self.server: DisplayServer | None = None
        self.discovery = None
        self.usb: UsbAccessoryHost | None = None
        self.running = False
        self.last_error = ""
        self.clients: dict[int, dict] = {}
        self.logs = collections.deque(maxlen=300)
        self.approvals: dict[str, tuple[asyncio.Future, ClientInfo, int]] = {}
        self.conn: Gio.DBusConnection | None = None
        self._notif_ids: dict[int, str] = {}
        self._quit = asyncio.Event()
        self._status_pending = False
        self._retry_pending = False
        self._want_running = False

    # ------------------------------------------------------------ logs/status
    def add_log(self, level: str, msg: str) -> None:
        self.logs.append({"t": time.strftime("%H:%M:%S"), "level": level, "msg": msg})
        self._emit("LogMessage", GLib.Variant("(ss)", (level, msg)))

    def _emit(self, name: str, params) -> None:
        if self.conn:
            try:
                self.conn.emit_signal(None, OBJ_PATH, BUS_NAME, name, params)
            except GLib.Error:
                pass

    def _backend_info(self) -> dict:
        """Backend escolhido, guardado por 30 s (a verificação consulta o X)."""
        key = (self.cfg.mode, self.cfg.monitor, self.cfg.position)
        cached = getattr(self, "_backend_cache", None)
        if cached and cached[0] == key and time.monotonic() - cached[1] < 30:
            return cached[2]
        info = {"name": "", "kind": "", "error": ""}
        try:
            b = registry.select(*key)
            info = {"name": b.name, "kind": b.kind, "description": tr(b.description), "error": ""}
        except Exception as e:  # noqa: BLE001
            info["error"] = str(e)
        self._backend_cache = (key, time.monotonic(), info)
        return info

    def status(self) -> dict:
        backend = self._backend_info()
        return {
            "version": __version__, "running": self.running, "error": self.last_error,
            "hint": hint_for(self.last_error), "port": self.cfg.port,
            "name": self.cfg.server_name or socket.gethostname(),
            "addresses": local_ipv4_addresses(), "session_type": session_type(),
            "desktop": desktop_name(), "backend": backend,
            "clients": list(self.clients.values()),
            "pending_approvals": [{"id": k, **_client_dict(v[1])} for k, v in self.approvals.items()],
            "codecs": self._codecs(),
            "usb": {"enabled": self.usb is not None,
                    "devices": self.usb.status() if self.usb else []},
        }

    @staticmethod
    def _codecs() -> dict:
        from .video.pipeline import available_encoders
        encs = available_encoders()
        return {"h264": bool(encs), "encoders": encs}

    def status_changed(self) -> None:
        if self._status_pending or not self.loop:
            return
        self._status_pending = True

        def fire():
            self._status_pending = False
            self._emit("StatusChanged", GLib.Variant("(s)", (json.dumps(self.status()),)))
        self.loop.call_later(0.2, fire)

    # --------------------------------------------------------------- servidor
    def _on_server_event(self, event: str, data) -> None:
        if event == "decoder-failed" and isinstance(data, ClientInfo):
            if data.instance_id and data.instance_id not in self.cfg.mjpeg_devices:
                self.cfg.mjpeg_devices.append(data.instance_id)
                self.cfg.save()
        elif isinstance(data, ClientInfo):
            if event == "client-disconnected":
                self.clients.pop(data.session_id, None)
            else:
                self.clients[data.session_id] = _client_dict(data)
        if event == "error":
            self.last_error = str(data)
            self._notify_desktop("ExtraScreen", str(data))
        if event != "stats" or self.clients:
            self.status_changed()

    async def start_server(self) -> tuple[bool, str]:
        self._want_running = True
        if self.running:
            return True, tr("já em execução")
        c = self.cfg
        opts = ServerOptions(port=c.port, fps=c.fps, bitrate_kbps=c.bitrate_kbps,
                             quality=c.quality, encoder=c.encoder, scale=c.scale,
                             allow_public=c.allow_public,
                             reconnect_grace_s=c.reconnect_grace_s, codec=c.codec,
                             resolution=c.resolution, force_h264=c.force_h264,
                             mjpeg_devices=set(c.mjpeg_devices))
        srv = DisplayServer(opts, registry.factory(c.mode, c.monitor, c.position),
                            approver=self._approve, notify=self._on_server_event)
        if c.input_enabled:
            from .input.router import InputRouter
            srv.input_handler = InputRouter(touch_mode=c.touch_mode)
        try:
            await srv.start()
            name = c.server_name or socket.gethostname()
            self.discovery, _ = await start_discovery(name, port=c.port,
                                                      allow_public=c.allow_public)
        except OSError as e:
            await srv.stop()
            self.last_error = tr("Não foi possível abrir a porta {porta}: {erro}",
                                 porta=c.port, erro=e.strerror or e)
            log.error(self.last_error)
            self.status_changed()
            # porta ocupada (ex.: outro servidor ainda encerrando): tenta de novo sozinho
            if not self._retry_pending:
                self._retry_pending = True

                async def retry():
                    await asyncio.sleep(5)
                    self._retry_pending = False
                    if not self.running and self._want_running:
                        await self.start_server()
                self.loop.create_task(retry())
            return False, self.last_error
        self.server = srv
        self.running = True
        self.last_error = ""
        log.info("servidor iniciado na porta %d", c.port)
        await self._sync_usb()
        self.status_changed()
        return True, "ok"

    async def _sync_usb(self, reset: bool = True) -> None:
        """Liga ou desliga a procura de aparelhos Android no cabo conforme a configuração."""
        want = self.running and self.cfg.usb_android
        if want and self.usb is None:
            self.usb = UsbAccessoryHost(self.cfg.server_name or socket.gethostname(),
                                        self.server.run_usb_session, notify=self._on_server_event)
            self.usb.start()
        elif not want and self.usb is not None:
            usb, self.usb = self.usb, None
            await usb.stop(reset)

    async def stop_server(self, restarting: bool = False) -> None:
        self._want_running = False
        if self.discovery:
            self.discovery.close()
            self.discovery = None
        if self.server:
            await self.server.stop()
            self.server = None
        was_running, self.running = self.running, False
        # numa reinicialização o aparelho continua no modo acessório; ao desligar, volta
        # ao modo normal (transferência de arquivos)
        await self._sync_usb(reset=not restarting)
        for fut, _info, _nid in self.approvals.values():
            if not fut.done():
                fut.set_result(False)
        self.approvals.clear()
        self.clients.clear()
        if was_running:
            log.info("servidor parado")
        self.status_changed()

    # --------------------------------------------------------------- aprovação
    async def _approve(self, info: ClientInfo) -> bool:
        c = self.cfg
        if info.instance_id and info.instance_id in c.allowed_devices:
            return True
        if c.approval == "auto":
            return True
        if c.approval == "allowlist":
            log.info("dispositivo %s não está na lista de permitidos", info.device_name)
            return False
        req = uuid.uuid4().hex[:8]
        fut = self.loop.create_future()
        nid = self._notify_desktop(
            tr("Novo dispositivo quer usar esta tela"),
            tr("{nome} ({sistema}, {endereco}) quer se conectar.", nome=info.device_name,
               sistema=info.os_name, endereco=info.peer.split(":")[0]),
            actions=["allow", tr("Permitir"), "always", tr("Sempre permitir"), "deny", tr("Recusar")],
            request=req)
        self.approvals[req] = (fut, info, nid)
        self._emit("ApprovalRequested", GLib.Variant("(ss)", (req, json.dumps(_client_dict(info)))))
        self.status_changed()
        try:
            return await fut
        finally:
            self.approvals.pop(req, None)
            self.status_changed()

    def answer(self, req: str, allow: bool, remember: bool) -> None:
        item = self.approvals.get(req)
        if not item:
            return
        fut, info, _ = item
        if allow and remember and info.instance_id:
            self.cfg.allowed_devices[info.instance_id] = info.device_name
            self.cfg.save()
        if not fut.done():
            fut.set_result(allow)

    # ---------------------------------------------------------- notificações
    def _notify_desktop(self, summary: str, body: str, actions=None, request: str = "") -> int:
        if not self.conn:
            return 0
        try:
            hints = {"urgency": GLib.Variant("y", 2 if actions else 1),
                     "desktop-entry": GLib.Variant("s", "br.extrascreen.ExtraScreen")}
            if actions:
                hints["resident"] = GLib.Variant("b", True)
            r = self.conn.call_sync(
                "org.freedesktop.Notifications", "/org/freedesktop/Notifications",
                "org.freedesktop.Notifications", "Notify",
                GLib.Variant("(susssasa{sv}i)", ("ExtraScreen", 0, "video-display", summary, body,
                                                 actions or [], hints, 0 if actions else 8000)),
                GLib.VariantType.new("(u)"), Gio.DBusCallFlags.NONE, 3000, None)
            nid = r.unpack()[0]
            if request:
                self._notif_ids[nid] = request
            return nid
        except GLib.Error as e:
            log.debug("notificação indisponível: %s", e.message)
            return 0

    def _on_notification_action(self, _c, _s, _p, _i, _sig, params, _d) -> None:
        nid, action = params.unpack()
        req = self._notif_ids.pop(nid, None)
        if req and self.loop:
            self.loop.call_soon_threadsafe(self.answer, req, action in ("allow", "always"),
                                           action == "always")

    # -------------------------------------------------------------------- D-Bus
    def _on_method(self, conn, sender, path, iface, method, params, invocation) -> None:
        fut = asyncio.run_coroutine_threadsafe(self._dispatch(method, params.unpack()), self.loop)

        def done(f):
            try:
                sig, value = f.result()
                invocation.return_value(GLib.Variant(sig, value) if sig else None)
            except Exception as e:  # noqa: BLE001
                invocation.return_dbus_error("br.extrascreen.Error", str(e))
        fut.add_done_callback(done)

    async def _dispatch(self, method: str, args: tuple):
        if method == "Start":
            ok, msg = await self.start_server()
            return "(bs)", (ok, msg)
        if method == "Stop":
            await self.stop_server()
            return None, None
        if method == "GetStatus":
            return "(s)", (json.dumps(self.status()),)
        if method == "GetConfig":
            return "(s)", (json.dumps(self.cfg.to_dict()),)
        if method == "SetConfig":
            before = self.cfg.to_dict()
            self.cfg.update(json.loads(args[0]))
            self.cfg.save()
            restart_keys = {"port", "allow_public", "server_name", "mode", "monitor", "position",
                            "fps", "quality", "bitrate_kbps", "encoder", "scale", "input_enabled",
                            "reconnect_grace_s", "codec", "resolution", "touch_mode"}
            if self.running and any(before[k] != getattr(self.cfg, k) for k in restart_keys):
                if self.clients:
                    log.info("novas configurações valem para as próximas conexões")
                    self._apply_live()
                else:
                    await self.stop_server(restarting=True)
                    await self.start_server()
            if before["language"] != self.cfg.language:
                set_language(self.cfg.language)
                self._backend_cache = None
            if before["usb_android"] != self.cfg.usb_android:
                await self._sync_usb()
            self.status_changed()
            return "(s)", (json.dumps(self.cfg.to_dict()),)
        if method == "DisconnectClient":
            if self.server:
                sess = self.server.sessions.get(args[0])
                if sess:
                    sess.info.instance_id = ""  # não reservar a tela
                    await sess.close(0, keep_display=False)
            return None, None
        if method == "AnswerApproval":
            self.answer(args[0], args[1], args[2])
            return None, None
        if method == "ForgetDevice":
            self.cfg.allowed_devices.pop(args[0], None)
            self.cfg.save()
            self.status_changed()
            return None, None
        if method == "GetLog":
            return "(s)", (json.dumps(list(self.logs)),)
        if method == "ListBackends":
            items = [{"name": n, "ok": ok, "reason": why, "description": tr(d)}
                     for n, ok, why, d in registry.probe_all(self.cfg.monitor)]
            return "(s)", (json.dumps(items),)
        if method == "ListMonitors":
            mons = []
            if session_type() == "x11":
                from .display.xrandr import list_monitors
                mons = [m.__dict__ for m in list_monitors()]
            return "(s)", (json.dumps(mons),)
        if method == "OpenFirewall":
            return "(s)", (await asyncio.to_thread(self._open_firewall),)
        if method == "RefreshCodecs":
            from .video.pipeline import refresh_encoders
            encs = await asyncio.to_thread(refresh_encoders)
            log.info("codecs disponíveis: %s", ", ".join(encs) or tr("nenhum H.264 (usando JPEG)"))
            self.status_changed()
            return "(s)", (json.dumps(encs),)
        if method == "Quit":
            self.loop.call_soon(self._quit.set)
            return None, None
        raise ValueError(f"método desconhecido: {method}")

    def _apply_live(self) -> None:
        if not self.server:
            return
        o = self.server.options
        c = self.cfg
        o.fps, o.quality, o.bitrate_kbps, o.encoder, o.scale, o.codec, o.resolution = (
            c.fps, c.quality, c.bitrate_kbps, c.encoder, c.scale, c.codec, c.resolution)
        self.server.backend_factory = registry.factory(c.mode, c.monitor, c.position)
        if self.server.input_handler is not None:
            self.server.input_handler.touch_mode = c.touch_mode   # vale na hora

    def _open_firewall(self) -> str:
        from .display import helper
        import ipaddress
        nets = set()
        for a in local_ipv4_addresses():
            net = ipaddress.ip_interface(f"{a['address']}/{a['prefix']}").network
            if net.is_private:
                nets.add(str(net))
        if not nets:
            return tr("Nenhuma rede local privada encontrada.")
        msgs = []
        for n in sorted(nets):
            try:
                helper.run("firewall-open", n)
                msgs.append(tr("liberado para {rede}", rede=n))
            except helper.HelperError as e:
                msgs.append(f"{n}: {e}")
        return "; ".join(msgs)

    # ----------------------------------------------------------------- execução
    async def run(self) -> int:
        self.loop = asyncio.get_running_loop()
        glib_loop.ensure_running()
        prepare_session()
        logging.getLogger("extrascreen").addHandler(_BusLogHandler(self))
        self.conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        node = Gio.DBusNodeInfo.new_for_xml(IFACE_XML)
        self.conn.register_object(OBJ_PATH, node.interfaces[0], self._on_method, None, None)
        owned = asyncio.Event()
        lost = asyncio.Event()
        Gio.bus_own_name_on_connection(
            self.conn, BUS_NAME, Gio.BusNameOwnerFlags.DO_NOT_QUEUE,
            lambda *_: self.loop.call_soon_threadsafe(owned.set),
            lambda *_: self.loop.call_soon_threadsafe(lost.set))
        self.conn.signal_subscribe("org.freedesktop.Notifications", "org.freedesktop.Notifications",
                                   "ActionInvoked", "/org/freedesktop/Notifications", None,
                                   Gio.DBusSignalFlags.NONE, self._on_notification_action, None)
        done, _ = await asyncio.wait([asyncio.create_task(owned.wait()),
                                      asyncio.create_task(lost.wait())],
                                     return_when=asyncio.FIRST_COMPLETED)
        if lost.is_set() and not owned.is_set():
            log.error("outro serviço ExtraScreen já está em execução nesta sessão")
            return 1
        log.info("serviço ExtraScreen %s pronto (%s, %s)", __version__, session_type(),
                 desktop_name() or "?")
        for sig in (signal.SIGINT, signal.SIGTERM):
            self.loop.add_signal_handler(sig, self._quit.set)
        if self.cfg.start_on_login:
            await self.start_server()
        await self._quit.wait()
        await self.stop_server()
        return 0


def prepare_session() -> None:
    """Proteções de sessão X11: erros do X não derrubam o processo e telas que
    sobraram de uma execução interrompida são removidas."""
    if session_type() != "x11":
        return
    from . import x11util
    x11util.install_error_handler()
    try:
        from .display.x11_forced import cleanup_stale
        cleanup_stale()
    except Exception as e:  # noqa: BLE001
        log.warning("limpeza de telas antigas falhou: %s", e)


def _client_dict(info: ClientInfo) -> dict:
    return {"session_id": info.session_id, "peer": info.peer, "instance_id": info.instance_id,
            "device_name": info.device_name, "os": info.os_name, "width": info.width,
            "height": info.height, "state": info.state, "display": info.display_name,
            "link": info.link, "interface": info.interface,
            "connected_at": info.connected_at, "stats": info.stats}


def main() -> int:
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    from .legacy import migrate
    migrate()
    return asyncio.run(Service().run())
