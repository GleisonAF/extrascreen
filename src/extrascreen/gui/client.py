"""Cliente D-Bus do serviço, usado pela interface gráfica."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from gi.repository import Gio, GLib

from ..i18n import tr

BUS_NAME = "br.extrascreen.Server1"
OBJ_PATH = "/br/extrascreen/Server1"
IFACE = "br.extrascreen.Server1"


class ServiceClient:
    def __init__(self):
        self.proxy: Gio.DBusProxy | None = None
        self._spawned: subprocess.Popen | None = None

    def connect(self) -> None:
        self.proxy = Gio.DBusProxy.new_for_bus_sync(
            Gio.BusType.SESSION, Gio.DBusProxyFlags.DO_NOT_LOAD_PROPERTIES, None,
            BUS_NAME, OBJ_PATH, IFACE, None)
        try:
            self.call("GetStatus")
        except GLib.Error:
            self._spawn_dev_service()

    def _spawn_dev_service(self) -> None:
        """Sem ativação D-Bus (execução a partir do código-fonte): inicia o serviço."""
        src = Path(__file__).resolve().parents[2]
        env = {**os.environ, "PYTHONPATH": str(src) + os.pathsep + os.environ.get("PYTHONPATH", "")}
        self._spawned = subprocess.Popen([sys.executable, "-m", "extrascreen.cli", "--service"],
                                         env=env, start_new_session=True)
        for _ in range(50):
            time.sleep(0.1)
            try:
                self.call("GetStatus")
                return
            except GLib.Error:
                continue
        raise RuntimeError(tr("não foi possível iniciar o serviço ExtraScreen"))

    def call(self, method: str, sig: str | None = None, *args, timeout: int = 15000):
        params = GLib.Variant(f"({sig})", args) if sig else None
        r = self.proxy.call_sync(method, params, Gio.DBusCallFlags.NONE, timeout, None)
        return r.unpack() if r is not None else ()

    def call_async(self, method: str, sig: str | None, args: tuple, callback=None,
                   timeout: int = 30000) -> None:
        params = GLib.Variant(f"({sig})", args) if sig else None

        def done(proxy, res):
            try:
                r = proxy.call_finish(res)
                if callback:
                    callback(r.unpack() if r is not None else (), None)
            except GLib.Error as e:
                if callback:
                    callback(None, e.message)
        self.proxy.call(method, params, Gio.DBusCallFlags.NONE, timeout, None, done)

    def status(self) -> dict:
        return json.loads(self.call("GetStatus")[0])

    def config(self) -> dict:
        return json.loads(self.call("GetConfig")[0])

    def set_config(self, data: dict, callback=None) -> None:
        self.call_async("SetConfig", "s", (json.dumps(data),), callback)

    def on_signal(self, handler) -> None:
        self.proxy.connect("g-signal", lambda _p, _s, name, params: handler(name, params.unpack()))
