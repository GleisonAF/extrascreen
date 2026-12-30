"""Encaminha toque, caneta, mouse e teclado do cliente para a tela correspondente.

As coordenadas chegam em pixels da área de exibição do cliente (``ref_w`` x
``ref_h``). Elas são convertidas para o quadro transmitido e, descontadas as
bordas do letterbox, para a área do desktop da tela daquela sessão.
"""

from __future__ import annotations

import asyncio
import logging
import os
import threading

from ..display.base import session_type
from ..protocol import HeaderType
from ..protocol.input import (
    KeyEvent, MouseEvent, MouseFlags, PenEvent, TouchEvent, parse_input,
)
from .gestures import Point, TouchMouse
from .keys import char_to_keysym, vk_to_keysym

log = logging.getLogger(__name__)

BTN_LEFT, BTN_MIDDLE, BTN_RIGHT = 1, 2, 3
EVDEV = {BTN_LEFT: 0x110, BTN_RIGHT: 0x111, BTN_MIDDLE: 0x112}
# NotifyPointerAxis do Mutter: 1 = fim do gesto (rolagem com inércia), 4 = origem dedo
AXIS_FINISH, AXIS_FINGER = 1, 4
TOUCH_MODES = ("mouse", "touch")


def map_point(session, x: float, y: float, ref_w: int, ref_h: int) -> tuple[float, float, bool]:
    """Retorna (x, y, dentro) relativo à tela da sessão (0..largura, 0..altura)."""
    d = session.display
    ow, oh = session.out_width or d.width, session.out_height or d.height
    fx = x * ow / ref_w if ref_w > 0 else x
    fy = y * oh / ref_h if ref_h > 0 else y
    if d.letterbox:
        s = min(ow / d.width, oh / d.height)
        offx, offy = (ow - d.width * s) / 2, (oh - d.height * s) / 2
    else:
        s, offx, offy = ow / d.width, 0.0, 0.0
    rx, ry = (fx - offx) / s, (fy - offy) / s
    inside = 0 <= rx < d.width and 0 <= ry < d.height
    return max(0.0, min(d.width - 1, rx)), max(0.0, min(d.height - 1, ry)), inside


class _X11Pointer:
    """Cursor pelo XTest; a rolagem vira cliques da roda (botões 4-7)."""
    STEP = 20.0

    def __init__(self, xt):
        self.xt = xt
        self._acc = [0.0, 0.0]

    def move(self, x, y):
        self.xt.move(int(x), int(y))

    def button(self, button, pressed):
        self.xt.button(button, pressed)

    def scroll(self, dx, dy):
        for i, (neg, pos), d in ((0, (6, 7), dx), (1, (4, 5), dy)):
            self._acc[i] += d
            while self._acc[i] >= self.STEP:
                self.xt.click(pos)
                self._acc[i] -= self.STEP
            while self._acc[i] <= -self.STEP:
                self.xt.click(neg)
                self._acc[i] += self.STEP

    def scroll_end(self):
        self._acc = [0.0, 0.0]


class _WaylandPointer:
    """Cursor do GNOME (desenhado na imagem enviada ao aparelho)."""

    def __init__(self, rd):
        self.rd = rd

    def move(self, x, y):
        self.rd.pointer_move(x, y)

    def reveal(self, x, y):
        self.rd.pointer_move(x + 0.4, y + 0.4)

    def button(self, button, pressed):
        self.rd.pointer_button(EVDEV[button], pressed)

    def scroll(self, dx, dy):
        self.rd.pointer_axis(dx, dy, AXIS_FINGER)

    def scroll_end(self):
        self.rd.pointer_axis(0.0, 0.0, AXIS_FINGER | AXIS_FINISH)


def _schedule(delay: float, fn):
    try:
        return asyncio.get_running_loop().call_later(delay, fn)
    except RuntimeError:
        t = threading.Timer(delay, fn)
        t.daemon = True
        t.start()
        return t


class InputRouter:
    """``touch_mode``: "mouse" (cursor visível, gestos viram cliques/rolagem) ou
    "touch" (toque nativo do GNOME, só no Wayland; no X11 é sempre mouse)."""

    def __init__(self, enabled: bool = True, touch_mode: str = "mouse"):
        self.enabled = enabled
        self.touch_mode = touch_mode if touch_mode in TOUCH_MODES else "mouse"
        self._xtest = None
        self._touch_down: dict[int, set[int]] = {}
        self._gestures: dict[int, TouchMouse] = {}
        self._x11_ptrs: dict[int, _X11Pointer] = {}

    def _gesture(self, sid: int) -> TouchMouse:
        g = self._gestures.get(sid)
        if g is None:
            g = self._gestures[sid] = TouchMouse(_schedule)
        return g

    def _x11(self):
        if self._xtest is None:
            from .x11 import XTestInjector
            self._xtest = XTestInjector(os.environ.get("DISPLAY"))
        return self._xtest

    def __call__(self, session, t: int, header, payload: bytes) -> None:
        if not self.enabled or session.display is None:
            return
        ev = parse_input(t, header.raw)
        if ev is None:
            return
        mutter = session.display.extra.get("session")
        if mutter is not None:
            self._wayland(session, mutter, ev)
        elif session_type() == "x11":
            self._xorg(session, ev)

    # ------------------------------------------------------------------ X11
    def _abs(self, session, x, y, rw, rh):
        rx, ry, inside = map_point(session, x, y, rw, rh)
        return int(session.display.x + rx), int(session.display.y + ry), inside

    def _xorg(self, session, ev) -> None:
        xt = self._x11()
        sid = session.info.session_id
        if isinstance(ev, TouchEvent):
            pts = [Point(p.x, p.y, *self._abs(session, p.x, p.y, ev.ref_w, ev.ref_h)[:2], p.up)
                   for p in ev.points]
            ptr = self._x11_ptrs.get(sid)
            if ptr is None or ptr.xt is not xt:
                ptr = self._x11_ptrs[sid] = _X11Pointer(xt)
            self._gesture(sid).handle(ptr, pts, ev.ref_w, ev.ref_h)
        elif isinstance(ev, PenEvent):
            x, y, _ = self._abs(session, ev.x, ev.y, ev.ref_w, ev.ref_h)
            down = self._touch_down.setdefault(sid, set())
            xt.move(x, y)
            if ev.contact and not ev.out_of_range and BTN_LEFT not in down:
                xt.button(BTN_LEFT, True)
                down.add(BTN_LEFT)
            elif (not ev.contact or ev.out_of_range) and BTN_LEFT in down:
                xt.button(BTN_LEFT, False)
                down.discard(BTN_LEFT)
        elif isinstance(ev, MouseEvent):
            self._mouse_buttons(ev, lambda b, p: xt.button(b, p),
                                lambda up: xt.click(4 if up else 5))
        elif isinstance(ev, KeyEvent):
            ks = char_to_keysym(ev.char) if ev.is_unicode else vk_to_keysym(ev.vk)
            if ks is None:
                log.debug("tecla sem mapeamento: vk=%#x", ev.vk)
                return
            if ev.is_unicode:
                xt.type_keysym(ks)
            else:
                xt.keysym(ks, not ev.released)

    @staticmethod
    def _mouse_buttons(ev: MouseEvent, button, wheel) -> None:
        f = ev.flags
        for flag, btn, pressed in ((MouseFlags.LEFT_DOWN, BTN_LEFT, True),
                                   (MouseFlags.LEFT_UP, BTN_LEFT, False),
                                   (MouseFlags.RIGHT_DOWN, BTN_RIGHT, True),
                                   (MouseFlags.RIGHT_UP, BTN_RIGHT, False),
                                   (MouseFlags.MIDDLE_DOWN, BTN_MIDDLE, True),
                                   (MouseFlags.MIDDLE_UP, BTN_MIDDLE, False)):
            if f & flag:
                button(btn, pressed)
        if f & MouseFlags.WHEEL and ev.data:
            wheel(ev.data > 0)

    # -------------------------------------------------------------- Wayland
    def _wayland(self, session, rd, ev) -> None:
        if isinstance(ev, TouchEvent) and self.touch_mode == "mouse":
            pts = [Point(p.x, p.y, *map_point(session, p.x, p.y, ev.ref_w, ev.ref_h)[:2], p.up)
                   for p in ev.points]
            self._gesture(session.info.session_id).handle(_WaylandPointer(rd), pts,
                                                          ev.ref_w, ev.ref_h)
        elif isinstance(ev, TouchEvent):
            for p in ev.points:
                x, y, _ = map_point(session, p.x, p.y, ev.ref_w, ev.ref_h)
                if p.down:
                    rd.touch_down(p.id, x, y)
                elif p.up:
                    rd.touch_up(p.id)
                else:
                    rd.touch_motion(p.id, x, y)
        elif isinstance(ev, PenEvent):
            x, y, _ = map_point(session, ev.x, ev.y, ev.ref_w, ev.ref_h)
            rd.pointer_move(x, y)
            sid = session.info.session_id
            down = self._touch_down.setdefault(sid, set())
            if ev.contact and not ev.out_of_range and BTN_LEFT not in down:
                rd.pointer_button(EVDEV[BTN_LEFT], True)
                down.add(BTN_LEFT)
            elif (not ev.contact or ev.out_of_range) and BTN_LEFT in down:
                rd.pointer_button(EVDEV[BTN_LEFT], False)
                down.discard(BTN_LEFT)
        elif isinstance(ev, MouseEvent):
            self._mouse_buttons(ev, lambda b, p: rd.pointer_button(EVDEV[b], p),
                                lambda up: rd.pointer_axis(0.0, -10.0 if up else 10.0))
        elif isinstance(ev, KeyEvent):
            ks = char_to_keysym(ev.char) if ev.is_unicode else vk_to_keysym(ev.vk)
            if ks is None:
                return
            if ev.is_unicode:
                rd.keysym(ks, True)
                rd.keysym(ks, False)
            else:
                rd.keysym(ks, not ev.released)


def is_input(t: int) -> bool:
    return t in (HeaderType.EVT_INPUT_TOUCH, HeaderType.EVT_INPUT_PEN,
                 HeaderType.EVT_INPUT_MOUSE, HeaderType.EVT_INPUT_KEYBOARD)
