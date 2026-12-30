"""Passagem do nome antigo (TelaExtra, até a versão 0.2.0) para ExtraScreen.

Traz a configuração, encerra o serviço antigo, que ocuparia a porta, e mantém o início
automático. Nada é encerrado enquanto o pacote antigo ainda estiver instalado.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import time
from pathlib import Path

from .config import config_dir

log = logging.getLogger("extrascreen.legacy")

OLD = "telaextra"
OLD_BUS_NAME = "br.telaextra.Server1"
OLD_OBJ_PATH = "/br/telaextra/Server1"
OLD_SERVER = Path("/usr/bin/telaextra-server")


def migrate() -> None:
    """Chamado ao iniciar o serviço, antes de ler a configuração."""
    copy_config()
    if OLD_SERVER.exists():
        return
    stop_old_service()
    move_screen_state()
    move_autostart()


def copy_config() -> bool:
    new = config_dir() / "config.json"
    old = config_dir().parent / OLD / "config.json"
    if new.exists() or not old.is_file():
        return False
    try:
        new.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(old, new)
    except OSError as e:
        log.warning("não foi possível copiar a configuração do TelaExtra: %s", e)
        return False
    log.info("configuração do TelaExtra copiada para %s", new)
    return True


def stop_old_service(timeout_s: float = 10.0) -> bool:
    """Pede ao serviço antigo que termine, para que ele mesmo remova a tela adicional."""
    from gi.repository import Gio, GLib
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)

        def running() -> bool:
            return bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus",
                                 "org.freedesktop.DBus", "NameHasOwner",
                                 GLib.Variant("(s)", (OLD_BUS_NAME,)), None,
                                 Gio.DBusCallFlags.NONE, 3000, None).unpack()[0]
        if not running():
            return False
        try:
            bus.call_sync(OLD_BUS_NAME, OLD_OBJ_PATH, OLD_BUS_NAME, "Quit", None, None,
                          Gio.DBusCallFlags.NO_AUTO_START, 5000, None)
        except GLib.Error as e:
            # o serviço pode sair antes de responder; o que vale é o nome ficar livre
            log.debug("Quit: %s", e.message)
        end = time.monotonic() + timeout_s
        while running():
            if time.monotonic() > end:
                log.warning("o serviço TelaExtra antigo não terminou")
                return False
            time.sleep(0.1)
    except GLib.Error as e:
        log.warning("não foi possível encerrar o serviço TelaExtra antigo: %s", e.message)
        return False
    log.info("serviço TelaExtra antigo encerrado")
    return True


def move_screen_state() -> None:
    """Telas que o programa antigo deixou para trás são removidas pela limpeza normal."""
    from .display.x11_forced import _state_file
    new = _state_file()
    old = new.parent.parent / OLD / new.name
    if old.is_file() and not new.exists():
        try:
            new.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(old, new)
        except OSError as e:
            log.warning("não foi possível ler as telas do TelaExtra: %s", e)


def move_autostart() -> bool:
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    links = [p for p in Path(base).glob(f"systemd/user/*.wants/{OLD}.service") if p.is_symlink()]
    if not links or not shutil.which("systemctl"):
        return False
    r = subprocess.run(["systemctl", "--user", "enable", "extrascreen.service"],
                       capture_output=True, text=True, check=False)
    if r.returncode != 0:
        log.warning("início automático não transferido: %s", r.stderr.strip())
        return False
    for p in links:
        p.unlink(missing_ok=True)
    return True
