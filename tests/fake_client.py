"""Cliente de teste que se comporta como o app oficial (descoberta, sessão, ACKs).

Uso: python3 tests/fake_client.py [host] [--frames N] [--size 1280x720]
"""

from __future__ import annotations

import argparse
import asyncio
import socket
import struct
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from extrascreen.protocol import (  # noqa: E402
    DISCOVERY_QUERY, HEADER_SIZE, HeaderType, PingOption, build_flow_control_ack,
    build_identification, parse_announce, parse_header,
)


def discover(port: int = 28252, timeout: float = 1.5, target: str = "255.255.255.255") -> list[dict]:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    s.settimeout(timeout)
    s.sendto(DISCOVERY_QUERY, (target, port))
    found = []
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        try:
            data, addr = s.recvfrom(1024)
        except socket.timeout:
            break
        info = parse_announce(data)
        info["from"] = addr[0]
        found.append(info)
    s.close()
    return found


def nal_types(au: bytes) -> list[int]:
    out, i = [], 0
    while True:
        j = au.find(b"\x00\x00\x01", i)
        if j < 0:
            return out
        out.append(au[j + 3] & 31)
        i = j + 3


async def session(host: str, port: int, width: int, height: int, frames: int,
                  ack: bool | int = True, timeout: float = 15.0, compression: int = 5,
                  ack_delay_ms: float = 0.0) -> dict:
    """``ack``: True confirma todos os quadros, False nenhum, N confirma só os N primeiros."""
    reader, writer = await asyncio.open_connection(host, port)
    writer.write(build_identification(width, height, device_name="cliente-falso",
                                      compression=compression,
                                      instance_id="{00000000-0000-0000-0000-teste000001}"))
    await writer.drain()
    result = {"visibility": None, "frames": 0, "keyframes": 0, "pings": 0,
              "sizes": set(), "first_nals": None, "slices": set(), "disconnect": None}
    t0 = time.monotonic()
    while result["frames"] < frames and time.monotonic() - t0 < timeout:
        remaining = timeout - (time.monotonic() - t0)
        try:
            raw = await asyncio.wait_for(reader.readexactly(HEADER_SIZE), max(0.05, remaining))
        except asyncio.TimeoutError:
            break
        h = parse_header(raw)
        payload = await reader.readexactly(h.payload_length) if h.payload_length else b""
        if h.type == HeaderType.VISIBILITY:
            result["visibility"] = h.i32(8)
        elif h.type == HeaderType.PING:
            result["pings"] += 1
            if h.u32(12) == PingOption.ECHO_REQUEST:
                reply = bytearray(HEADER_SIZE)
                struct.pack_into("<iiI", reply, 0, HeaderType.PING, 0, 0)
                struct.pack_into("<I", reply, 12, PingOption.ECHO_REPLY)
                writer.write(bytes(reply))
        elif h.type == HeaderType.FRAMEBUFFER:
            # mesmas validações que o cliente oficial faz
            assert h.i32(16) > 0, "pitch inválido"
            assert 1 <= h.i32(48) <= 100, "qualidade inválida"
            assert h.i32(64) in (0, 1), "fragmento inválido"
            expected = 3 if compression == 3 else 4
            assert h.i32(40) == expected, f"compressão {h.i32(40)} (esperado {expected})"
            if expected == 3:
                assert payload[:2] == b"\xff\xd8", "quadro MJPEG não começa com SOI"
                y1, y2 = h.i32(28), h.i32(36)
                assert 0 <= y1 < y2 <= h.i32(12), "faixa fora da tela"
                result.setdefault("strips", []).append((y1, y2))
                result["frames"] += 1
                result["sizes"].add((h.i32(8), h.i32(12)))
                if ack:
                    writer.write(build_flow_control_ack())
                await writer.drain()
                continue
            types = nal_types(payload)
            if result["first_nals"] is None:
                result["first_nals"] = types
            if 5 in types:
                result["keyframes"] += 1
            result["slices"].add(sum(1 for t in types if t in (1, 5)))
            result["sizes"].add((h.i32(8), h.i32(12)))
            result["frames"] += 1
            result.setdefault("times", []).append(time.monotonic())
            if ack is True or (ack is not False and result["frames"] <= ack):
                if ack_delay_ms:
                    # simula rede Wi-Fi + processamento do app: confirma depois de um atraso
                    asyncio.get_running_loop().call_later(
                        ack_delay_ms / 1000, lambda: writer.write(build_flow_control_ack()))
                else:
                    writer.write(build_flow_control_ack())
        elif h.type == HeaderType.DISCONNECT:
            result["disconnect"] = h.i32(8)
            break
        await writer.drain()
    result["elapsed"] = time.monotonic() - t0
    writer.close()
    return result


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("host", nargs="?", default="127.0.0.1")
    p.add_argument("--port", type=int, default=28252)
    p.add_argument("--frames", type=int, default=60)
    p.add_argument("--size", default="1280x720")
    p.add_argument("--discover", action="store_true")
    p.add_argument("--mjpeg", action="store_true", help="pede MJPEG em vez de H.264")
    p.add_argument("--ack-delay", type=float, default=0.0, help="atraso das confirmações (ms)")
    a = p.parse_args()
    if a.discover:
        print("descoberta:", discover(a.port, target=a.host if a.host != "127.0.0.1" else "127.0.0.1"))
    w, h = (int(x) for x in a.size.split("x"))
    r = asyncio.run(session(a.host, a.port, w, h, a.frames, compression=3 if a.mjpeg else 5,
                            ack_delay_ms=a.ack_delay))
    r["fps"] = round(r["frames"] / r["elapsed"], 1) if r["elapsed"] else 0
    print(r)
    return 0 if r["frames"] >= a.frames and r["visibility"] == 1 else 1


if __name__ == "__main__":
    sys.exit(main())
