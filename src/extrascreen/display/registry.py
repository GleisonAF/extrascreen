"""Escolha automática do backend de tela conforme a sessão gráfica."""

from __future__ import annotations

from ..i18n import tr
from .base import Backend, DisplayError
from .mirror_x11 import MirrorX11Backend


def all_backends(monitor: str = "", position: str = "right") -> list[Backend]:
    backends: list[Backend] = []
    try:
        from .mutter_virtual import MutterMirrorBackend, MutterVirtualBackend
        backends.append(MutterVirtualBackend())
        backends.append(MutterMirrorBackend(monitor))
    except ImportError:
        pass
    try:
        from .x11_forced import X11ForcedConnectorBackend
        backends.append(X11ForcedConnectorBackend(position))
    except ImportError:
        pass
    try:
        from .portal_mirror import PortalMirrorBackend
        backends.append(PortalMirrorBackend())
    except ImportError:
        pass
    backends.append(MirrorX11Backend(monitor))
    return backends


def probe_all(monitor: str = ""):
    for b in all_backends(monitor):
        ok, why = b.probe()
        yield b.name, ok, why, b.description


def select(mode: str = "auto", monitor: str = "", position: str = "right") -> Backend:
    candidates = all_backends(monitor, position)
    if mode not in ("auto", "extend", "mirror"):
        for b in candidates:
            if b.name == mode:
                ok, why = b.probe()
                if not ok:
                    raise DisplayError(tr("backend {nome} indisponível: {motivo}", nome=b.name, motivo=why))
                return b
        raise DisplayError(tr("backend desconhecido: {nome}", nome=mode))
    reasons = []
    # "estender" também cai no espelho: sem tela adicional possível (ex.: monitor
    # físico na mesma placa no X11), o aparelho ao menos mostra a imagem.
    for kind in (("mirror",) if mode == "mirror" else ("extend", "mirror")):
        for b in candidates:
            if b.kind != kind:
                continue
            ok, why = b.probe()
            if ok:
                return b
            reasons.append(f"{b.name}: {why}")
    raise DisplayError(tr("nenhum backend de tela disponível ({motivos})", motivos="; ".join(reasons)))


def factory(mode: str = "auto", monitor: str = "", position: str = "right"):
    def make() -> Backend:
        return select(mode, monitor, position)
    return make
