"""Respondedor UDP da descoberta automática (porta 28252)."""

from __future__ import annotations

import asyncio
import logging
import socket

from ..protocol import PORT, ServerFlags, ServerOsType, build_announce, is_discovery_query
from .netutil import is_allowed_peer, source_ip_for

log = logging.getLogger(__name__)


class DiscoveryProtocol(asyncio.DatagramProtocol):
    def __init__(self, server_name: str, port: int, flags: int, allow_public: bool):
        self.server_name = server_name
        self.port = port
        self.flags = flags
        self.allow_public = allow_public
        self.transport: asyncio.DatagramTransport | None = None
        self.seen: dict[str, int] = {}

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data: bytes, addr):
        ip = addr[0]
        if not is_discovery_query(data):
            return
        if not is_allowed_peer(ip, self.allow_public):
            log.warning("descoberta ignorada de endereço não permitido %s", ip)
            return
        self.seen[ip] = self.seen.get(ip, 0) + 1
        if self.seen[ip] == 1:
            log.info("pedido de descoberta de %s:%s", ip, addr[1])
        reply = build_announce(self.server_name, source_ip_for(ip), port=self.port,
                               os_type=ServerOsType.UNKNOWN, flags=self.flags)
        self.transport.sendto(reply, addr)


async def start_discovery(server_name: str, *, port: int = PORT, bind: str = "0.0.0.0",
                          flags: int = ServerFlags.PEN | ServerFlags.FEATURE_8,
                          allow_public: bool = False):
    loop = asyncio.get_running_loop()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    sock.bind((bind, port))
    transport, proto = await loop.create_datagram_endpoint(
        lambda: DiscoveryProtocol(server_name, port, flags, allow_public), sock=sock)
    log.info("descoberta UDP ativa em %s:%d", bind, port)
    return transport, proto
