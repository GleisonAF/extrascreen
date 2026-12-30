"""Proteção contra erros do X11.

O tratador padrão da Xlib encerra o processo inteiro em qualquer erro de
protocolo. Um ``BadMatch`` do ``ximagesrc`` (área capturada fora da tela depois
que o arranjo dos monitores muda) derrubava o serviço e deixava a tela criada
para trás. Este módulo instala um tratador que só registra o erro.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import logging
import time

log = logging.getLogger(__name__)
_handler = None
_last_log = 0.0
errors = 0


class _XErrorEvent(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("display", ctypes.c_void_p),
                ("resourceid", ctypes.c_ulong), ("serial", ctypes.c_ulong),
                ("error_code", ctypes.c_ubyte), ("request_code", ctypes.c_ubyte),
                ("minor_code", ctypes.c_ubyte)]


_HANDLER_T = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(_XErrorEvent))


def _on_error(_dpy, ev) -> int:
    global _last_log, errors
    errors += 1
    now = time.monotonic()
    if now - _last_log > 5:
        _last_log = now
        e = ev.contents
        log.warning("erro do X ignorado (código %d, requisição %d.%d); total %d",
                    e.error_code, e.request_code, e.minor_code, errors)
    return 0


def install_error_handler() -> bool:
    global _handler
    if _handler is not None:
        return True
    try:
        x11 = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
    except OSError:
        return False
    x11.XSetErrorHandler.restype = ctypes.c_void_p
    x11.XSetErrorHandler.argtypes = [_HANDLER_T]
    _handler = _HANDLER_T(_on_error)  # mantém a referência viva
    x11.XSetErrorHandler(_handler)
    return True
