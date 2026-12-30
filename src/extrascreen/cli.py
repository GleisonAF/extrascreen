"""Linha de comando: ``extrascreen-server``."""

from __future__ import annotations

import argparse
import asyncio
import logging
import signal
import socket
import sys

from . import __version__
from .i18n import set_language, tr
from .net.discovery import start_discovery
from .net.netutil import local_ipv4_addresses
from .net.server import DisplayServer, ServerOptions

log = logging.getLogger("extrascreen")


def make_backend_factory(mode: str, monitor: str = ""):
    from .display import registry
    return registry.factory(mode, monitor=monitor)


async def run_server(args) -> int:
    opts = ServerOptions(port=args.port, bind=args.bind, fps=args.fps,
                         bitrate_kbps=args.bitrate, quality=args.quality,
                         encoder=args.encoder, scale=args.scale,
                         allow_public=args.allow_public, codec=args.codec,
                         max_inflight=args.window, resolution=args.resolution)
    from .service import prepare_session
    prepare_session()
    factory = make_backend_factory(args.mode, args.monitor)
    server = DisplayServer(opts, factory)
    if not args.no_input:
        from .input.router import InputRouter
        server.input_handler = InputRouter()
    await server.start()
    name = args.name or socket.gethostname()
    transport, _ = await start_discovery(name, port=args.port, bind=args.bind,
                                         allow_public=args.allow_public)
    usb = None
    if not args.no_usb:
        from .net.usb import UsbAccessoryHost
        usb = UsbAccessoryHost(name, server.run_usb_session)
        usb.start()
    print(f"ExtraScreen {__version__} — " + tr("servidor '{nome}' na porta {porta}",
                                             nome=name, porta=args.port))
    for a in local_ipv4_addresses():
        print(f"  {a['kind']:<32} {a['address']}  ({a['interface']})")
    print(tr("Abra o app spacedesk no celular/tablet; Ctrl+C encerra."))
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)
    await stop.wait()
    print(tr("encerrando..."))
    transport.close()
    await server.stop()
    if usb:
        await usb.stop()
    return 0


def main(argv: list[str] | None = None) -> int:
    from .config import Config
    set_language(Config.load().language)
    p = argparse.ArgumentParser(prog="extrascreen-server",
                                description=tr("Servidor de monitor remoto compatível com spacedesk"))
    p.add_argument("--mode", default="auto", help="auto | extend | mirror | BACKEND")
    p.add_argument("--monitor", default="", help=tr("monitor a espelhar (ex.: eDP-1)"))
    p.add_argument("--port", type=int, default=28252)
    p.add_argument("--bind", default="0.0.0.0")
    p.add_argument("--name", default="", help=tr("nome anunciado na rede"))
    p.add_argument("--fps", type=int, default=60)
    p.add_argument("--bitrate", type=int, default=8000, help="kbit/s (x264)")
    p.add_argument("--quality", type=int, default=75, help="1..100")
    p.add_argument("--encoder", default="auto", help="auto | vaapi | x264")
    p.add_argument("--codec", default="auto", help="auto | h264 | mjpeg")
    p.add_argument("--window", type=int, default=0, help=tr("quadros em voo sem confirmação (0 = automático)"))
    p.add_argument("--resolution", default="auto", help="auto | 720p | 1080p | 1440p | 2160p")
    p.add_argument("--scale", type=float, default=1.0, help=tr("fator sobre a resolução do cliente"))
    p.add_argument("--allow-public", action="store_true", help=tr("aceitar IPs públicos (não recomendado)"))
    p.add_argument("--no-input", action="store_true", help=tr("ignorar toque/teclado do cliente"))
    p.add_argument("--no-usb", action="store_true",
                   help=tr("não usar o cabo USB com o app Android (modo acessório)"))
    p.add_argument("--list-backends", action="store_true")
    p.add_argument("--service", action="store_true",
                   help=tr("modo serviço (API D-Bus br.extrascreen.Server1, usado pela interface)"))
    p.add_argument("--self-test", action="store_true", help=tr("verifica dependências e sai"))
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args(argv)
    if args.service:
        from .service import main as service_main
        return service_main()
    if args.self_test:
        from .selftest import run as selftest
        return selftest()
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if args.list_backends:
        from .display import registry
        for name, ok, why, desc in registry.probe_all():
            print(f"{'OK ' if ok else '-- '} {name:<16} {tr(desc)} — {why}")
        return 0
    try:
        return asyncio.run(run_server(args))
    except OSError as e:
        print(tr("erro: {erro}", erro=e), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
