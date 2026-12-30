"""Verificação rápida de dependências (``extrascreen-server --self-test``)."""

from __future__ import annotations

from .i18n import tr


def run() -> int:
    ok = True

    def check(name: str, fn) -> None:
        nonlocal ok
        try:
            detail = fn()
            print(f"OK    {name}{': ' + str(detail) if detail else ''}")
        except Exception as e:  # noqa: BLE001
            ok = False
            print(f"{tr('FALHA')} {name}: {e}")

    def gst():
        from .video.pipeline import available_encoders, gst_init, has_element
        gst_init()
        missing = [e for e in ("appsink", "videoconvert", "videoscale", "videorate")
                   if not has_element(e)]
        if missing:
            raise RuntimeError(tr("faltam elementos: {lista}", lista=", ".join(missing)))
        encs = available_encoders()
        if not encs:
            raise RuntimeError(tr("nenhum encoder H.264 disponível (instale gstreamer1.0-plugins-ugly)"))
        return "encoders " + ", ".join(encs)

    def protocol():
        from .protocol import build_identification, parse_header, Identification, HEADER_SIZE
        raw = build_identification(800, 600)
        Identification.parse(parse_header(raw[:HEADER_SIZE]), raw[HEADER_SIZE:])
        return "SMPL 4.8"

    def backends():
        from .display import registry
        return "; ".join(f"{n}={tr('sim') if o else tr('não')}" for n, o, _w, _d in registry.probe_all())

    def gtk():
        import gi
        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw, Gtk  # noqa: F401
        return f"GTK {Gtk.get_major_version()}.{Gtk.get_minor_version()}"

    check("GStreamer", gst)
    check(tr("Protocolo"), protocol)
    check(tr("Backends de tela"), backends)
    check(tr("Interface GTK4/libadwaita"), gtk)
    return 0 if ok else 1
