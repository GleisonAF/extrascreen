"""Espelhamento de um monitor existente em sessões X11 (ximagesrc)."""

from __future__ import annotations

import os

from ..i18n import N_, tr
from .base import Backend, Display, DisplayError, session_type
from .xrandr import list_monitors


class MirrorX11Backend(Backend):
    name = "mirror-x11"
    kind = "mirror"
    description = N_("Espelhar um monitor (X11)")

    def __init__(self, monitor: str = ""):
        self.monitor = monitor

    def probe(self) -> tuple[bool, str]:
        if session_type() != "x11" or not os.environ.get("DISPLAY"):
            return False, tr("requer uma sessão X11")
        if not list_monitors():
            return False, tr("xrandr não listou monitores")
        return True, "ok"

    def pick_monitor(self):
        mons = list_monitors()
        if not mons:
            raise DisplayError(tr("nenhum monitor encontrado pelo xrandr"))
        for m in mons:
            if self.monitor and m.name == self.monitor:
                return m
        for m in mons:
            if m.primary:
                return m
        return mons[0]

    async def create(self, width: int, height: int, label: str, fps: int) -> Display:
        m = self.pick_monitor()
        source = (f"ximagesrc display-name={os.environ.get('DISPLAY', ':0')} "
                  f"startx={m.x} starty={m.y} endx={m.x + m.width - 1} endy={m.y + m.height - 1} "
                  f"use-damage=false show-pointer=true ! video/x-raw,framerate={fps}/1")
        return Display(name=m.name, x=m.x, y=m.y, width=m.width, height=m.height,
                       source=source, kind="mirror", letterbox=True, backend=self,
                       extra={"fps": fps})

    def current_geometry(self, display: Display):
        for m in list_monitors():
            if m.name == display.name:
                return m.x, m.y, m.width, m.height
        return None
