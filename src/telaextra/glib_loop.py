"""Laço GLib em segundo plano (sinais D-Bus do Mutter/portal chegam por ele)."""

from __future__ import annotations

import threading

from gi.repository import GLib

_thread: threading.Thread | None = None
_loop: GLib.MainLoop | None = None


def ensure_running() -> None:
    global _thread, _loop
    if _thread and _thread.is_alive():
        return
    _loop = GLib.MainLoop()
    _thread = threading.Thread(target=_loop.run, name="glib-main", daemon=True)
    _thread.start()
