"""Descoberta na rede local.

O cliente envia o datagrama UDP ``SPACEDESK-NET-CLIENT\\0`` em broadcast para a
porta 28252 (e em unicast para servidores já conhecidos). O servidor responde
para o endereço de origem com um anúncio de 308 bytes:

    0..256   nome do servidor (UTF-16LE, preenchido com zeros)
    256..260 IPv4 (o cliente sobrescreve com o IP de origem do datagrama)
    260..264 porta TCP
    264..268 tipo de sistema do servidor (ServerOsType)
    280..284 flags de capacidade (ServerFlags)
"""

from __future__ import annotations

import ipaddress
import struct

from .constants import ANNOUNCE_SIZE, DISCOVERY_QUERY, PORT, ServerOsType

__all__ = ["is_discovery_query", "build_announce", "parse_announce"]


def is_discovery_query(data: bytes) -> bool:
    return data.rstrip(b"\x00") == DISCOVERY_QUERY.rstrip(b"\x00")


def build_announce(name: str, ip: str = "0.0.0.0", *, port: int = PORT,
                   os_type: int = ServerOsType.UNKNOWN, flags: int = 0) -> bytes:
    buf = bytearray(ANNOUNCE_SIZE)
    raw_name = name.encode("utf-16-le")[:254]
    buf[0:len(raw_name)] = raw_name
    # o cliente lê o inteiro em little-endian e o interpreta como big-endian
    struct.pack_into("<I", buf, 256, int(ipaddress.IPv4Address(ip)))
    struct.pack_into("<iii", buf, 260, port, int(os_type), 0)
    struct.pack_into("<I", buf, 280, flags)
    return bytes(buf)


def parse_announce(data: bytes) -> dict:
    if len(data) < ANNOUNCE_SIZE:
        raise ValueError(f"anúncio curto: {len(data)} bytes")
    name_raw = data[0:256]
    end = 0
    while end + 1 < len(name_raw) and (name_raw[end] or name_raw[end + 1]):
        end += 2
    return {
        "name": name_raw[:end].decode("utf-16-le"),
        "ip": str(ipaddress.IPv4Address(struct.unpack_from("<I", data, 256)[0])),
        "port": struct.unpack_from("<i", data, 260)[0],
        "os_type": struct.unpack_from("<i", data, 264)[0],
        "flags": struct.unpack_from("<I", data, 280)[0],
    }
