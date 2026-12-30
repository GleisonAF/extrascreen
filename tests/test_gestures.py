"""Toque convertido em mouse: cliques, arrasto, clique direito e rolagem."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from extrascreen.input.gestures import LEFT, RIGHT, Point, TouchMouse  # noqa: E402
from extrascreen.input.router import _X11Pointer  # noqa: E402


class Ptr:
    def __init__(self):
        self.log = []

    def move(self, x, y):
        self.log.append(("move", round(x), round(y)))

    def button(self, b, pressed):
        self.log.append(("btn", b, pressed))

    def scroll(self, dx, dy):
        self.log.append(("scroll", round(dx), round(dy)))

    def scroll_end(self):
        self.log.append(("end",))


class Timers:
    def __init__(self):
        self.pending = []

    def __call__(self, delay, fn):
        t = _T(fn)
        self.pending.append(t)
        return t

    def fire(self):
        for t in self.pending:
            if not t.cancelled:
                t.fn()
        self.pending.clear()


class _T:
    def __init__(self, fn):
        self.fn, self.cancelled = fn, False

    def cancel(self):
        self.cancelled = True


def pt(x, y, up=False):
    return Point(x, y, x * 2, y * 2, up)       # desktop = 2x o aparelho


def make(now=[0.0]):
    timers = Timers()
    return TouchMouse(timers, clock=lambda: now[0]), timers, Ptr()


def buttons(p):
    return [e for e in p.log if e[0] == "btn"]


def test_tap_is_click_with_cursor_at_finger():
    g, _t, p = make()
    g.handle(p, [pt(100, 50)], 1920, 1200)
    assert p.log == [("move", 200, 100)]           # cursor aparece onde encostou
    g.handle(p, [pt(101, 50, up=True)], 1920, 1200)
    assert buttons(p) == [("btn", LEFT, True), ("btn", LEFT, False)]


def test_drag_presses_at_origin_and_releases():
    g, _t, p = make()
    g.handle(p, [pt(100, 100)], 1920, 1200)
    g.handle(p, [pt(160, 100)], 1920, 1200)
    g.handle(p, [pt(200, 100)], 1920, 1200)
    g.handle(p, [pt(200, 100, up=True)], 1920, 1200)
    assert p.log == [("move", 200, 200), ("btn", LEFT, True), ("move", 320, 200),
                     ("move", 400, 200), ("move", 400, 200), ("btn", LEFT, False)]


def test_long_press_is_right_click_only():
    g, t, p = make()
    g.handle(p, [pt(100, 100)], 1920, 1200)
    t.fire()
    g.handle(p, [pt(100, 100, up=True)], 1920, 1200)
    assert buttons(p) == [("btn", RIGHT, True), ("btn", RIGHT, False)]


def test_two_fingers_scroll_without_click():
    g, t, p = make()
    g.handle(p, [pt(100, 300)], 1920, 1200)
    g.handle(p, [pt(100, 300), pt(200, 300)], 1920, 1200)
    g.handle(p, [pt(100, 250), pt(200, 250)], 1920, 1200)      # dedos sobem
    g.handle(p, [pt(100, 250, up=True), pt(200, 250)], 1920, 1200)
    g.handle(p, [pt(200, 250, up=True)], 1920, 1200)
    t.fire()                                                    # clique direito cancelado
    assert buttons(p) == []
    assert ("scroll", 0, 100) in p.log                          # conteúdo acompanha: rola para baixo
    assert p.log[-1] == ("end",)


def test_double_tap_uses_same_point():
    now = [0.0]
    g, _t, p = make(now)
    g.handle(p, [pt(100, 100)], 1920, 1200)
    g.handle(p, [pt(100, 100, up=True)], 1920, 1200)
    now[0] = 0.2
    g.handle(p, [pt(106, 104)], 1920, 1200)
    g.handle(p, [pt(106, 104, up=True)], 1920, 1200)
    clicks = [e for i, e in enumerate(p.log) if e[0] == "move" and i + 1 < len(p.log)
              and p.log[i + 1] == ("btn", LEFT, True)]
    assert clicks == [("move", 200, 200), ("move", 200, 200)]


def test_x11_scroll_turns_into_wheel_clicks():
    class XT:
        def __init__(self):
            self.clicks = []

        def click(self, b):
            self.clicks.append(b)
    xt = XT()
    ptr = _X11Pointer(xt)
    ptr.scroll(0, 45)       # para baixo: 2 cliques do botão 5
    ptr.scroll(0, -20)      # para cima: 1 clique do botão 4 (sobra 5 + -20 = -15)
    assert xt.clicks == [5, 5]
    ptr.scroll(0, -10)
    assert xt.clicks == [5, 5, 4]


def test_reveal_nudges_cursor_only_while_still():
    class RPtr(Ptr):
        def reveal(self, x, y):
            self.log.append(("reveal", round(x), round(y)))
    t = Timers()
    g, p = TouchMouse(t, clock=lambda: 0.0), RPtr()
    g.handle(p, [pt(100, 100)], 1920, 1200)
    reveal = t.pending[1]
    reveal.fn()
    assert p.log[-1] == ("reveal", 200, 200)
    g.handle(p, [pt(200, 100)], 1920, 1200)     # virou arrasto: não mexe mais no cursor
    n = len(p.log)
    reveal.fn()
    assert len(p.log) == n
