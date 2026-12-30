"""Chamada do helper privilegiado (pkexec no pacote instalado; sudo -n em desenvolvimento)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

from ..i18n import N_, tr

INSTALLED = Path("/usr/libexec/extrascreen/vdisplay-helper")
SOURCE = Path(__file__).resolve().parents[3] / "helper" / "vdisplay-helper"
POLKIT_ACTION = Path("/usr/share/polkit-1/actions/br.extrascreen.helper.policy")


class HelperError(Exception):
    pass


def _sudo_ok() -> bool:
    if not shutil.which("sudo"):
        return False
    return subprocess.run(["sudo", "-n", "true"], capture_output=True, check=False).returncode == 0


def helper_command() -> list[str] | None:
    """Comando para executar o helper sem pedir senha, ou None se impossível."""
    if os.geteuid() == 0:
        return [str(INSTALLED if INSTALLED.exists() else SOURCE)]
    if INSTALLED.exists() and POLKIT_ACTION.exists() and shutil.which("pkexec"):
        return ["pkexec", str(INSTALLED)]
    if SOURCE.exists() and _sudo_ok():
        return ["sudo", "-n", "/usr/bin/python3", "-IE", str(SOURCE)]
    return None


def available() -> tuple[bool, str]:
    if helper_command() is None:
        return False, (tr("helper de privilégio não instalado (instale o pacote .deb) "
                       "ou sudo sem senha indisponível"))
    return True, "ok"


def run(*args: str, timeout: float = 30) -> dict:
    cmd = helper_command()
    if cmd is None:
        raise HelperError(available()[1])
    r = subprocess.run([*cmd, *args], capture_output=True, text=True, timeout=timeout, check=False)
    try:
        data = json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise HelperError(tr("helper falhou ({codigo}): {erro}", codigo=r.returncode,
                             erro=r.stderr.strip() or r.stdout.strip()))
    if not data.get("ok"):
        raise HelperError(tr(data.get("error") or N_("erro desconhecido")))
    return data
