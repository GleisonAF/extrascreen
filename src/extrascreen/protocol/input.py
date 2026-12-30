"""Decodificação dos eventos de entrada enviados pelo cliente.

TOQUE (12): 8 x, 12 y (pixels da área de exibição do cliente), 16/20 largura e
altura dessa área, 24 (u16) flags, 26 (u16) id do dedo, 28 tempo (ms),
32 quantidade de pontos extras; cada extra em 36 + 12*i: x, y, (u16) flags,
(u16) id. Flags: 2 = encostou, 4 = soltou, 1 = em contato/movendo.
CANETA (13): 8/12 largura/altura de referência, 16/20 x/y (float),
32 pressão (float), 36 (byte) em contato, 39 (byte) 1 = saiu do alcance.
MOUSE (10): 8 x, 12 y, 16 dados (roda), 20 flags (MouseFlags), 24 tempo.
TECLADO (11): 8 código virtual (padrão Windows), 12 caractere Unicode ou
scancode, 16 flags (1 estendida, 2 soltou, 4 Unicode, 8 scancode).
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field

from .constants import HeaderType


class TouchFlags:
    MOVE = 0x1
    DOWN = 0x2
    UP = 0x4


class MouseFlags:
    MOVE = 0x1
    LEFT_DOWN = 0x2
    LEFT_UP = 0x4
    RIGHT_DOWN = 0x8
    RIGHT_UP = 0x10
    MIDDLE_DOWN = 0x20
    MIDDLE_UP = 0x40
    WHEEL = 0x800
    HWHEEL = 0x1000
    ABSOLUTE = 0x8000


class KeyFlags:
    EXTENDED = 0x1
    KEYUP = 0x2
    UNICODE = 0x4
    SCANCODE = 0x8


@dataclass
class TouchPoint:
    id: int
    x: int
    y: int
    flags: int

    @property
    def down(self) -> bool:
        return bool(self.flags & TouchFlags.DOWN)

    @property
    def up(self) -> bool:
        return bool(self.flags & TouchFlags.UP)


@dataclass
class TouchEvent:
    ref_w: int
    ref_h: int
    time_ms: int
    points: list[TouchPoint] = field(default_factory=list)


@dataclass
class PenEvent:
    ref_w: int
    ref_h: int
    x: float
    y: float
    pressure: float
    contact: bool
    out_of_range: bool


@dataclass
class MouseEvent:
    x: int
    y: int
    data: int
    flags: int


@dataclass
class KeyEvent:
    vk: int
    char: int
    flags: int

    @property
    def released(self) -> bool:
        return bool(self.flags & KeyFlags.KEYUP)

    @property
    def is_unicode(self) -> bool:
        return bool(self.flags & KeyFlags.UNICODE)


def _i(raw: bytes, off: int) -> int:
    return struct.unpack_from("<i", raw, off)[0]


def _h(raw: bytes, off: int) -> int:
    return struct.unpack_from("<H", raw, off)[0]


def _f(raw: bytes, off: int) -> float:
    return struct.unpack_from("<f", raw, off)[0]


def parse_input(t: int, raw: bytes):
    if t == HeaderType.EVT_INPUT_TOUCH:
        ev = TouchEvent(ref_w=_i(raw, 16), ref_h=_i(raw, 20), time_ms=_i(raw, 28) & 0xFFFFFFFF)
        ev.points.append(TouchPoint(_h(raw, 26), _i(raw, 8), _i(raw, 12), _h(raw, 24)))
        extra = max(0, min(7, _i(raw, 32)))
        for k in range(extra):
            off = 36 + 12 * k
            if off + 12 > len(raw):
                break
            ev.points.append(TouchPoint(_h(raw, off + 10), _i(raw, off), _i(raw, off + 4),
                                        _h(raw, off + 8)))
        return ev
    if t == HeaderType.EVT_INPUT_PEN:
        return PenEvent(ref_w=_i(raw, 8), ref_h=_i(raw, 12), x=_f(raw, 16), y=_f(raw, 20),
                        pressure=_f(raw, 32), contact=raw[36] == 1, out_of_range=raw[39] == 1)
    if t == HeaderType.EVT_INPUT_MOUSE:
        return MouseEvent(x=_i(raw, 8), y=_i(raw, 12), data=_i(raw, 16), flags=_i(raw, 20))
    if t == HeaderType.EVT_INPUT_KEYBOARD:
        return KeyEvent(vk=_i(raw, 8), char=_i(raw, 12), flags=_i(raw, 16))
    return None
