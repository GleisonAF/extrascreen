"""Leitura e controle de saídas/monitores via xrandr (sessões X11)."""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass


@dataclass
class Monitor:
    name: str
    x: int
    y: int
    width: int
    height: int
    primary: bool


@dataclass
class Output:
    name: str
    connected: bool
    active: bool
    x: int = 0
    y: int = 0
    width: int = 0
    height: int = 0
    modes: list[str] | None = None


def _run(args: list[str], timeout: float = 10) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False,
                          env={**os.environ})


class _XRRMonitorInfo(__import__("ctypes").Structure):
    import ctypes as _c
    _fields_ = [("name", _c.c_ulong), ("primary", _c.c_int), ("automatic", _c.c_int),
                ("noutput", _c.c_int), ("x", _c.c_int), ("y", _c.c_int), ("width", _c.c_int),
                ("height", _c.c_int), ("mwidth", _c.c_int), ("mheight", _c.c_int),
                ("outputs", _c.POINTER(_c.c_ulong))]


_xr = {"lock": __import__("threading").Lock()}


def _monitors_xlib() -> list[Monitor] | None:
    """Lê os monitores pelo XRandR numa conexão persistente: não cria processo nem
    sonda as saídas de vídeo (a sondagem do `xrandr` trava o X — e o ponteiro —
    por até ~110 ms)."""
    import ctypes
    import ctypes.util
    with _xr["lock"]:
        try:
            if "dpy" not in _xr:
                x11 = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
                xrr = ctypes.CDLL(ctypes.util.find_library("Xrandr") or "libXrandr.so.2")
                x11.XOpenDisplay.restype = ctypes.c_void_p
                x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
                x11.XDefaultRootWindow.restype = ctypes.c_ulong
                x11.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
                x11.XGetAtomName.restype = ctypes.c_void_p
                x11.XGetAtomName.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
                x11.XFree.argtypes = [ctypes.c_void_p]
                xrr.XRRGetMonitors.restype = ctypes.POINTER(_XRRMonitorInfo)
                xrr.XRRGetMonitors.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int,
                                               ctypes.POINTER(ctypes.c_int)]
                xrr.XRRFreeMonitors.argtypes = [ctypes.POINTER(_XRRMonitorInfo)]
                dpy = x11.XOpenDisplay(None)
                if not dpy:
                    return None
                _xr.update(x11=x11, xrr=xrr, dpy=dpy, root=x11.XDefaultRootWindow(dpy))
            x11, xrr, dpy = _xr["x11"], _xr["xrr"], _xr["dpy"]
            n = ctypes.c_int(0)
            arr = xrr.XRRGetMonitors(dpy, _xr["root"], 1, ctypes.byref(n))
            mons = []
            for i in range(n.value):
                m = arr[i]
                p = x11.XGetAtomName(dpy, m.name)
                name = ctypes.cast(p, ctypes.c_char_p).value.decode() if p else f"monitor{i}"
                if p:
                    x11.XFree(p)
                mons.append(Monitor(name, m.x, m.y, m.width, m.height, bool(m.primary)))
            if arr:
                xrr.XRRFreeMonitors(arr)
            return mons
        except (OSError, AttributeError, ValueError):
            return None


def list_monitors() -> list[Monitor]:
    mons = _monitors_xlib()
    if mons is not None:
        return mons
    r = _run(["xrandr", "--current", "--listmonitors"])
    mons = []
    for line in r.stdout.splitlines()[1:]:
        m = re.match(r"\s*\d+:\s+\+(\*?)(\S+)\s+(\d+)/\d+x(\d+)/\d+\+(-?\d+)\+(-?\d+)", line)
        if m:
            mons.append(Monitor(m.group(2), int(m.group(5)), int(m.group(6)),
                                int(m.group(3)), int(m.group(4)), bool(m.group(1))))
    return mons


def list_outputs(probe: bool = False) -> list[Output]:
    """``probe=True`` sonda as portas (lento, trava o X); o padrão usa o estado atual."""
    r = _run(["xrandr", "--query"] if probe else ["xrandr", "--current", "--query"])
    outs: list[Output] = []
    cur: Output | None = None
    for line in r.stdout.splitlines():
        m = re.match(r"^(\S+) (connected|disconnected)( primary)?\s*(?:(\d+)x(\d+)\+(-?\d+)\+(-?\d+))?", line)
        if m:
            cur = Output(m.group(1), m.group(2) == "connected", m.group(4) is not None,
                         int(m.group(6) or 0), int(m.group(7) or 0),
                         int(m.group(4) or 0), int(m.group(5) or 0), [])
            outs.append(cur)
            continue
        mm = re.match(r"^\s+(\S+)\s+[\d.]+", line)
        if mm and cur is not None:
            cur.modes.append(mm.group(1))
    return outs


def screen_size() -> tuple[int, int]:
    r = _run(["xrandr", "--current", "--query"])
    m = re.search(r"current (\d+) x (\d+)", r.stdout)
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


def cvt_modeline(width: int, height: int, refresh: int = 60) -> tuple[str, list[str]]:
    """Modeline CVT com blanking reduzido (menor pixel clock)."""
    r = _run(["cvt", "-r", str(width), str(height), str(refresh)])
    m = re.search(r'Modeline\s+"([^"]+)"\s+(.*)', r.stdout)
    if not m:
        r = _run(["cvt", str(width), str(height), str(refresh)])
        m = re.search(r'Modeline\s+"([^"]+)"\s+(.*)', r.stdout)
    if not m:
        raise RuntimeError(f"cvt não gerou modo para {width}x{height}")
    return m.group(1), m.group(2).split()


def xrandr(*args: str) -> subprocess.CompletedProcess:
    return _run(["xrandr", *args], timeout=20)
