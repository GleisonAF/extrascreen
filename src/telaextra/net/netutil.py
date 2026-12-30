"""Utilidades de rede: endereços locais e política de acesso."""

from __future__ import annotations

import ipaddress
import json
import os
import socket
import subprocess

from ..i18n import tr


def is_allowed_peer(ip: str, allow_public: bool = False) -> bool:
    """Aceita só loopback, link-local e redes privadas (RFC 1918 / ULA) por padrão."""
    try:
        addr = ipaddress.ip_address(ip.split("%")[0])
    except ValueError:
        return False
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    if addr.is_loopback or addr.is_private or addr.is_link_local:
        return True
    return allow_public


def link_kind(ifname: str) -> str:
    """'wifi', 'usb', 'ethernet' ou 'local', pelo sysfs da interface de rede."""
    if not ifname or ifname == "lo":
        return "local"
    base = f"/sys/class/net/{ifname}"
    if os.path.exists(f"{base}/wireless") or os.path.exists(f"{base}/phy80211"):
        return "wifi"
    try:
        dev = os.path.realpath(f"{base}/device")
        sub = os.path.realpath(f"{base}/device/subsystem")
    except OSError:
        return "ethernet"
    if "/usb" in dev or sub.endswith("/bus/usb"):
        return "usb"
    return "ethernet"


def interface_for_local_ip(ip: str) -> tuple[str, str]:
    """Interface e tipo de ligação que possuem o endereço local ``ip``."""
    if ip.startswith("127.") or ip == "::1":
        return "lo", "local"
    for a in local_ipv4_addresses():
        if a["address"] == ip:
            return a["interface"], a["link"]
    return "", "local"


def local_ipv4_addresses() -> list[dict]:
    """Interfaces IPv4 ativas (nome, endereço, prefixo, broadcast)."""
    try:
        out = subprocess.run(["ip", "-j", "-4", "addr", "show", "up"], capture_output=True,
                             text=True, timeout=3, check=False).stdout
        data = json.loads(out or "[]")
    except (OSError, ValueError, subprocess.SubprocessError):
        data = []
    result = []
    for iface in data:
        name = iface.get("ifname", "")
        if name == "lo":
            continue
        for a in iface.get("addr_info", []):
            if a.get("family") != "inet":
                continue
            net = ipaddress.ip_interface(f"{a['local']}/{a.get('prefixlen', 32)}")
            result.append({
                "interface": name,
                "address": a["local"],
                "prefix": a.get("prefixlen", 32),
                "broadcast": a.get("broadcast") or str(net.network.broadcast_address),
                "kind": describe_interface(name, a["local"]),
                "link": link_kind(name),
            })
    return result


def describe_interface(name: str, address: str) -> str:
    kind = link_kind(name)
    if kind == "wifi":
        return "Wi-Fi"
    if kind == "usb":
        if address.startswith("172.20.10."):
            return tr("Cabo USB (Acesso Pessoal do iPhone)")
        return tr("Cabo USB (ancoragem do celular)")
    if kind == "ethernet":
        return tr("Cabo de rede")
    return name


def source_ip_for(peer_ip: str) -> str:
    """IP local usado para alcançar o cliente (para o anúncio de descoberta)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((peer_ip, 9))
        return s.getsockname()[0]
    except OSError:
        return "0.0.0.0"
    finally:
        s.close()
