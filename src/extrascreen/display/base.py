"""Interface comum dos backends de tela (monitor virtual ou espelhamento)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from ..i18n import tr


class DisplayError(Exception):
    """Falha ao criar ou controlar a tela; a mensagem é mostrada ao usuário."""


@dataclass
class Display:
    """Uma tela entregue a um cliente.

    ``source`` é o trecho GStreamer que produz a imagem; ``x``/``y``/``width``/
    ``height`` delimitam a área correspondente no desktop (usada para mapear
    toque e mouse).
    """

    name: str
    x: int
    y: int
    width: int
    height: int
    source: str
    kind: str = "mirror"            # mirror | extend
    letterbox: bool = True
    backend: "Backend | None" = None
    extra: dict = field(default_factory=dict)

    async def close(self) -> None:
        if self.backend:
            await self.backend.release(self)

    async def resize(self, width: int, height: int) -> "Display":
        if self.backend:
            return await self.backend.resize(self, width, height)
        return self

    def set_region(self, x: int, y: int, w: int, h: int) -> None:
        """Atualiza a área capturada (ximagesrc) depois que a tela mudou de lugar."""
        import re
        self.x, self.y, self.width, self.height = x, y, w, h
        self.source = re.sub(r"startx=-?\d+ starty=-?\d+ endx=-?\d+ endy=-?\d+",
                             f"startx={x} starty={y} endx={x + w - 1} endy={y + h - 1}",
                             self.source)


class Backend:
    name = "base"
    kind = "mirror"
    description = ""

    def probe(self) -> tuple[bool, str]:
        return False, tr("não implementado")

    async def create(self, width: int, height: int, label: str, fps: int) -> Display:
        raise DisplayError(tr("não implementado"))

    async def release(self, display: Display) -> None:
        return None

    async def resize(self, display: Display, width: int, height: int) -> Display:
        await self.release(display)
        return await self.create(width, height, display.name, display.extra.get("fps", 60))

    def enforce(self, display: Display):
        """Corrige a tela se o sistema a alterou; retorna a geometria nova ou None."""
        return None

    def current_geometry(self, display: Display) -> tuple[int, int, int, int] | None:
        """Posição/tamanho atuais da tela no desktop (None = não se aplica)."""
        return None


def session_type() -> str:
    t = os.environ.get("XDG_SESSION_TYPE", "")
    if t:
        return t
    if os.environ.get("WAYLAND_DISPLAY"):
        return "wayland"
    if os.environ.get("DISPLAY"):
        return "x11"
    return "tty"


def desktop_name() -> str:
    return os.environ.get("XDG_CURRENT_DESKTOP", "")
