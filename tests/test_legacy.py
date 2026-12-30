"""Passagem do nome antigo (TelaExtra) para ExtraScreen, em pastas e barramento isolados."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from extrascreen import legacy
from extrascreen.config import Config

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    old = tmp_path / "config" / "telaextra"
    old.mkdir(parents=True)
    (old / "config.json").write_text(json.dumps(
        {"mode": "extend", "position": "left", "allowed_devices": {"abc": "Tablet"}}))
    return tmp_path


def test_config_is_copied_and_old_one_kept(home):
    assert legacy.copy_config()
    cfg = Config.load()
    assert (cfg.mode, cfg.position, cfg.allowed_devices) == ("extend", "left", {"abc": "Tablet"})
    assert (home / "config/telaextra/config.json").exists()


def test_new_config_is_never_overwritten(home):
    Config(mode="mirror").save()
    assert not legacy.copy_config()
    assert Config.load().mode == "mirror"


def test_nothing_is_stopped_while_old_package_is_installed(home, monkeypatch):
    monkeypatch.setattr(legacy, "OLD_SERVER", home / "telaextra-server")
    legacy.OLD_SERVER.write_text("")

    def fail(*_a):
        raise AssertionError("não deveria ser chamado")
    for name in ("stop_old_service", "move_screen_state", "move_autostart"):
        monkeypatch.setattr(legacy, name, fail)
    legacy.migrate()
    assert Config.load().mode == "extend"


def test_leftover_screens_are_handed_over(home):
    old = home / "cache/telaextra/x11-telas.json"
    old.parent.mkdir(parents=True)
    old.write_text('{"HDMI-1": {}}')
    legacy.move_screen_state()
    assert (home / "cache/extrascreen/x11-telas.json").read_text() == '{"HDMI-1": {}}'
    assert not old.exists()


@pytest.mark.parametrize("code,moved", [(0, True), (1, False)])
def test_autostart(home, monkeypatch, code, moved):
    link = home / "config/systemd/user/graphical-session.target.wants/telaextra.service"
    link.parent.mkdir(parents=True)
    link.symlink_to("/usr/lib/systemd/user/telaextra.service")
    bindir = home / "bin"
    bindir.mkdir()
    fake = bindir / "systemctl"
    fake.write_text(f'#!/bin/sh\necho "$@" > "{home}/args"\nexit {code}\n')
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bindir}:{os.environ['PATH']}")
    assert legacy.move_autostart() is moved
    assert (home / "args").read_text().strip() == "--user enable extrascreen.service"
    assert link.is_symlink() is not moved


OLD_SERVICE = '''
import sys
from gi.repository import Gio, GLib
loop = GLib.MainLoop()
xml = "<node><interface name='br.telaextra.Server1'><method name='Quit'/></interface></node>"
bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
def call(c, s, p, i, m, a, inv):
    if len(sys.argv) > 1:
        loop.quit()                      # sai sem responder, como o serviço real pode fazer
        return
    inv.return_value(None)
    GLib.timeout_add(300, loop.quit)
bus.register_object("/br/telaextra/Server1", Gio.DBusNodeInfo.new_for_xml(xml).interfaces[0], call, None, None)
Gio.bus_own_name_on_connection(bus, "br.telaextra.Server1", 0, lambda *_: print("ok", flush=True), None)
loop.run()
'''

STOP = '''
import subprocess, sys
from extrascreen import legacy
assert legacy.stop_old_service() is False           # nada em execução
for extra in ([], ["sem-resposta"]):
    p = subprocess.Popen([sys.executable, "-c", sys.argv[1], *extra], stdout=subprocess.PIPE)
    assert p.stdout.readline().strip() == b"ok"
    assert legacy.stop_old_service() is True
    assert p.wait(5) == 0
print("encerrado")
'''


@pytest.mark.skipif(not shutil.which("dbus-run-session"), reason="sem dbus-run-session")
def test_old_service_is_asked_to_quit():
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    r = subprocess.run(["dbus-run-session", "--", sys.executable, "-c", STOP, OLD_SERVICE],
                       env=env, capture_output=True, text=True, timeout=40)
    assert r.stdout.strip().endswith("encerrado"), r.stderr
