from extrascreen.display import registry
from extrascreen.display.base import Backend


class Fake(Backend):
    def __init__(self, name, kind, ok):
        self.name, self.kind, self._ok = name, kind, ok

    def probe(self):
        return self._ok, "" if self._ok else "indisponível"


def test_extend_falls_back_to_mirror(monkeypatch):
    fakes = [Fake("ext", "extend", False), Fake("mir", "mirror", True)]
    monkeypatch.setattr(registry, "all_backends", lambda *a, **k: fakes)
    assert registry.select("extend").name == "mir"
    assert registry.select("auto").name == "mir"


def test_mirror_never_extends(monkeypatch):
    fakes = [Fake("ext", "extend", True), Fake("mir", "mirror", True)]
    monkeypatch.setattr(registry, "all_backends", lambda *a, **k: fakes)
    assert registry.select("mirror").name == "mir"
    assert registry.select("extend").name == "ext"
