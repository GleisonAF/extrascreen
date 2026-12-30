"""Injeção de mouse e teclado no X11 via extensão XTest (ctypes, sem dependências extras)."""

from __future__ import annotations

import ctypes
import ctypes.util
import logging

log = logging.getLogger(__name__)


class XTestInjector:
    def __init__(self, display_name: str | None = None):
        self.x11 = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
        self.xtst = ctypes.CDLL(ctypes.util.find_library("Xtst") or "libXtst.so.6")
        self.x11.XOpenDisplay.restype = ctypes.c_void_p
        self.x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
        self.x11.XFlush.argtypes = [ctypes.c_void_p]
        self.x11.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        self.x11.XKeysymToKeycode.restype = ctypes.c_ubyte
        self.x11.XkbKeycodeToKeysym.argtypes = [ctypes.c_void_p, ctypes.c_ubyte, ctypes.c_int, ctypes.c_int]
        self.x11.XkbKeycodeToKeysym.restype = ctypes.c_ulong
        self.x11.XGetKeyboardMapping.argtypes = [ctypes.c_void_p, ctypes.c_ubyte, ctypes.c_int,
                                                 ctypes.POINTER(ctypes.c_int)]
        self.x11.XGetKeyboardMapping.restype = ctypes.POINTER(ctypes.c_ulong)
        self.x11.XChangeKeyboardMapping.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                                                    ctypes.POINTER(ctypes.c_ulong), ctypes.c_int]
        self.x11.XFree.argtypes = [ctypes.c_void_p]
        self.x11.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.xtst.XTestFakeMotionEvent.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                                                   ctypes.c_int, ctypes.c_ulong]
        self.xtst.XTestFakeButtonEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int,
                                                   ctypes.c_ulong]
        self.xtst.XTestFakeKeyEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int,
                                                ctypes.c_ulong]
        self.dpy = self.x11.XOpenDisplay(display_name.encode() if display_name else None)
        if not self.dpy:
            raise RuntimeError("não foi possível abrir o display X para injetar entrada")
        self._spare: int | None = None

    def move(self, x: int, y: int) -> None:
        self.xtst.XTestFakeMotionEvent(self.dpy, -1, int(x), int(y), 0)
        self.x11.XFlush(self.dpy)

    def button(self, button: int, pressed: bool) -> None:
        self.xtst.XTestFakeButtonEvent(self.dpy, button, 1 if pressed else 0, 0)
        self.x11.XFlush(self.dpy)

    def click(self, button: int) -> None:
        self.button(button, True)
        self.button(button, False)

    def _find_spare_keycode(self) -> int | None:
        if self._spare is not None:
            return self._spare
        per = ctypes.c_int(0)
        syms = self.x11.XGetKeyboardMapping(self.dpy, 8, 248, ctypes.byref(per))
        try:
            for i in range(247, -1, -1):
                if all(syms[i * per.value + j] == 0 for j in range(per.value)):
                    self._spare = 8 + i
                    break
        finally:
            self.x11.XFree(syms)
        return self._spare

    def keysym(self, keysym: int, pressed: bool) -> None:
        kc = self.x11.XKeysymToKeycode(self.dpy, keysym)
        shift = False
        if kc:
            base = self.x11.XkbKeycodeToKeysym(self.dpy, kc, 0, 0)
            shift = base != keysym and self.x11.XkbKeycodeToKeysym(self.dpy, kc, 0, 1) == keysym
        else:
            kc = self._find_spare_keycode()
            if not kc:
                log.warning("sem keycode livre para o keysym %#x", keysym)
                return
            arr = (ctypes.c_ulong * 2)(keysym, keysym)
            self.x11.XChangeKeyboardMapping(self.dpy, kc, 2, arr, 1)
            self.x11.XSync(self.dpy, 0)
        shift_kc = self.x11.XKeysymToKeycode(self.dpy, 0xFFE1)
        if shift and pressed:
            self.xtst.XTestFakeKeyEvent(self.dpy, shift_kc, 1, 0)
        self.xtst.XTestFakeKeyEvent(self.dpy, kc, 1 if pressed else 0, 0)
        if shift and not pressed:
            self.xtst.XTestFakeKeyEvent(self.dpy, shift_kc, 0, 0)
        self.x11.XFlush(self.dpy)

    def type_keysym(self, keysym: int) -> None:
        self.keysym(keysym, True)
        self.keysym(keysym, False)
