"""Toque do aparelho convertido em mouse: o cursor aparece onde o dedo encosta.

Gestos:
  * tocar = clique; dois toques rápidos no mesmo lugar = clique duplo;
  * encostar e arrastar = arrastar com o botão esquerdo (seleção, mover janelas);
  * segurar parado ~0,6 s = clique direito (menu de contexto);
  * dois dedos = rolagem (o conteúdo acompanha os dedos).

O botão esquerdo só é apertado quando o dedo se move ou solta: assim encostar o
segundo dedo (rolagem) ou segurar (clique direito) não gera um clique a mais.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Callable, Protocol

LEFT, RIGHT = 1, 3
LONG_PRESS_S = 0.6
DOUBLE_TAP_S = 0.4
REVEAL_S = 0.05


class Pointer(Protocol):
    def move(self, x: float, y: float) -> None: ...
    def button(self, button: int, pressed: bool) -> None: ...
    def scroll(self, dx: float, dy: float) -> None: ...    # dy > 0 = rolar para baixo
    def scroll_end(self) -> None: ...


@dataclass
class Point:
    cx: float           # coordenadas no aparelho (distâncias do gesto)
    cy: float
    x: float            # coordenadas no desktop (onde o cursor vai)
    y: float
    up: bool


class TouchMouse:
    def __init__(self, schedule: Callable[[float, Callable[[], None]], object],
                 clock: Callable[[], float] = time.monotonic):
        self._schedule = schedule
        self._clock = clock
        self.ptr: Pointer | None = None
        self.state = "idle"      # idle | pending | drag | held | scroll
        self._origin: Point | None = None
        self._timer = None
        self._last_avg = (0.0, 0.0)
        self._last_tap: tuple[float, Point] | None = None

    def handle(self, ptr: Pointer, points: list[Point], ref_w: int, ref_h: int) -> None:
        self.ptr = ptr
        slop = max(12.0, min(ref_w, ref_h) * 0.015)
        active = [p for p in points if not p.up]
        if len(active) >= 2:
            self._two_fingers(active)
            return
        if not active:
            self._release(points[0])
            return
        p = active[0]
        if self.state == "idle":
            self.state = "pending"
            self._origin = p
            ptr.move(p.x, p.y)
            self._timer = self._schedule(LONG_PRESS_S, self._long_press)
            if hasattr(ptr, "reveal"):
                self._schedule(REVEAL_S, self._reveal)
        elif self.state == "pending":
            o = self._origin
            if math.hypot(p.cx - o.cx, p.cy - o.cy) > slop:
                self._cancel_timer()
                ptr.button(LEFT, True)       # o cursor já está na origem
                ptr.move(p.x, p.y)
                self.state = "drag"
        elif self.state in ("drag", "held"):
            ptr.move(p.x, p.y)
        # "scroll" com um dedo restante: espera soltar todos

    def _two_fingers(self, active: list[Point]) -> None:
        ax = sum(p.x for p in active) / len(active)
        ay = sum(p.y for p in active) / len(active)
        if self.state != "scroll":
            self._cancel_timer()
            if self.state == "drag":
                self.ptr.button(LEFT, False)
            self.state = "scroll"
            self.ptr.move(ax, ay)            # rola o que está sob os dedos
        else:
            dx, dy = ax - self._last_avg[0], ay - self._last_avg[1]
            if dx or dy:
                self.ptr.scroll(-dx, -dy)
        self._last_avg = (ax, ay)

    def _release(self, p: Point) -> None:
        ptr = self.ptr
        if self.state == "pending":
            self._cancel_timer()
            now = self._clock()
            o = self._origin
            target = o
            if self._last_tap:
                t, prev = self._last_tap
                if now - t < DOUBLE_TAP_S and math.hypot(o.cx - prev.cx, o.cy - prev.cy) < 40:
                    target = prev            # mesmo ponto: o sistema reconhece o clique duplo
            ptr.move(target.x, target.y)
            ptr.button(LEFT, True)
            ptr.button(LEFT, False)
            self._last_tap = (now, target)
        elif self.state == "drag":
            ptr.move(p.x, p.y)
            ptr.button(LEFT, False)
        elif self.state == "scroll":
            ptr.scroll_end()
        self.state = "idle"

    def _reveal(self) -> None:
        # No GNOME o quadro em que o cursor entra no monitor virtual sai sem o cursor;
        # um segundo movimento (menos de 1 pixel) faz o cursor aparecer já no 1º toque.
        if self.state in ("pending", "held") and self._origin is not None:
            self.ptr.reveal(self._origin.x, self._origin.y)

    def _long_press(self) -> None:
        self._timer = None
        if self.state != "pending" or self.ptr is None:
            return
        self.ptr.button(RIGHT, True)
        self.ptr.button(RIGHT, False)
        self.state = "held"

    def _cancel_timer(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None
