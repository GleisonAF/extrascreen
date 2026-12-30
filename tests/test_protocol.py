import struct
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from extrascreen.protocol import (  # noqa: E402
    ANNOUNCE_SIZE, DISCOVERY_QUERY, HEADER_SIZE, ClientType, Compression, HeaderType,
    Identification, OsType, PingOption, ProtocolError, ServerFlags, build_announce,
    build_disconnect, build_framebuffer_header, build_identification, build_ping,
    build_visibility, is_discovery_query, parse_announce, parse_header,
)
from extrascreen.protocol.input import (  # noqa: E402
    KeyEvent, MouseEvent, PenEvent, TouchEvent, parse_input,
)


def test_identification_roundtrip():
    raw = build_identification(1792, 828, instance_id="{abc-123}", device_name="iPhone",
                               os_type=OsType.IOS, fps=30)
    assert len(raw) == HEADER_SIZE + 334
    h = parse_header(raw[:HEADER_SIZE])
    assert h.type == HeaderType.IDENTIFICATION and h.payload_length == 334
    ident = Identification.parse(h, raw[HEADER_SIZE:])
    assert ident.version == (4, 8)
    assert (ident.width, ident.height) == (1792, 828)
    assert ident.os_type == OsType.IOS and ident.fps == 30
    assert ident.client_type == ClientType.DISPLAY_MONITOR
    assert ident.instance_id == "{abc-123}" and ident.device_name == "iPhone"
    assert ident.wants_h264


def test_reidentification_without_payload():
    raw = build_identification(828, 1792, with_payload=False)
    h = parse_header(raw)
    ident = Identification.parse(h, b"")
    assert (ident.width, ident.height) == (828, 1792)
    assert not ident.has_payload


def test_header_rejects_bad_sizes():
    with pytest.raises(ProtocolError):
        parse_header(b"\x00" * 10)
    bad = bytearray(HEADER_SIZE)
    struct.pack_into("<ii", bad, 0, 2, -5)
    with pytest.raises(ProtocolError):
        parse_header(bytes(bad))


def client_validates_framebuffer(raw: bytes) -> bool:
    """Reproduz as verificações que o cliente oficial faz em cada FRAMEBUFFER."""
    h = parse_header(raw)
    w, hh, pitch = h.i32(8), h.i32(12), h.i32(16)
    x1, y1, x2, y2 = h.i32(24), h.i32(28), h.i32(32), h.i32(36)
    if (y2 - y1) > hh and (x2 - x1) > w:
        return False
    if pitch <= 0:
        return False
    comp = h.i32(40)
    if not 0 <= comp <= 6:
        return False
    if comp in (Compression.MJPEG, Compression.H264):
        if not 1 <= h.i32(48) <= 100 or h.i32(44) < 0:
            return False
        if h.i32(64) not in (0, 1):
            return False
    return True


@pytest.mark.parametrize("quality", [0, 1, 50, 100, 150])
def test_framebuffer_header_passes_client_validation(quality):
    raw = build_framebuffer_header(1792, 828, 12345, quality=quality)
    h = parse_header(raw)
    assert h.type == HeaderType.FRAMEBUFFER and h.payload_length == 12345
    assert client_validates_framebuffer(raw)


def test_server_control_messages():
    v = parse_header(build_visibility(True))
    assert v.type == HeaderType.VISIBILITY and v.i32(8) == 1 and v.payload_length == 0
    p = parse_header(build_ping())
    assert p.type == HeaderType.PING and p.u32(12) == PingOption.ECHO_REQUEST
    d = parse_header(build_disconnect(0))
    assert d.type == HeaderType.DISCONNECT and d.payload_length == 0


def test_discovery_announce():
    assert is_discovery_query(DISCOVERY_QUERY)
    assert not is_discovery_query(b"OUTRA-COISA")
    flags = ServerFlags.PEN | ServerFlags.FEATURE_8
    raw = build_announce("meu-pc", "192.168.0.10", flags=flags)
    assert len(raw) == ANNOUNCE_SIZE
    info = parse_announce(raw)
    assert info == {"name": "meu-pc", "ip": "192.168.0.10", "port": 28252,
                    "os_type": 0, "flags": flags}
    # o cliente lê o IP como inteiro LE e o interpreta como big-endian
    assert struct.unpack_from("<I", raw, 256)[0] == (192 << 24) | (168 << 16) | 10
    assert not info["flags"] & ServerFlags.ENCRYPTION


def _hdr(t):
    b = bytearray(HEADER_SIZE)
    struct.pack_into("<ii", b, 0, t, 0)
    return b


def test_touch_parse():
    b = _hdr(HeaderType.EVT_INPUT_TOUCH)
    struct.pack_into("<iiii", b, 8, 100, 200, 1792, 828)
    struct.pack_into("<HH", b, 24, 3, 0)
    struct.pack_into("<ii", b, 28, 999, 1)
    struct.pack_into("<iiHH", b, 36, 300, 400, 3, 1)
    ev = parse_input(HeaderType.EVT_INPUT_TOUCH, bytes(b))
    assert isinstance(ev, TouchEvent) and (ev.ref_w, ev.ref_h) == (1792, 828)
    assert [(p.id, p.x, p.y, p.down) for p in ev.points] == [(0, 100, 200, True), (1, 300, 400, True)]


def test_pen_mouse_key_parse():
    b = _hdr(HeaderType.EVT_INPUT_PEN)
    struct.pack_into("<iiff", b, 8, 1000, 800, 10.5, 20.25)
    struct.pack_into("<f", b, 32, 0.5)
    b[36] = 1
    ev = parse_input(HeaderType.EVT_INPUT_PEN, bytes(b))
    assert isinstance(ev, PenEvent) and ev.contact and ev.pressure == 0.5 and ev.x == 10.5
    m = _hdr(HeaderType.EVT_INPUT_MOUSE)
    struct.pack_into("<i", m, 20, 8)
    assert isinstance(parse_input(HeaderType.EVT_INPUT_MOUSE, bytes(m)), MouseEvent)
    k = _hdr(HeaderType.EVT_INPUT_KEYBOARD)
    struct.pack_into("<iii", k, 8, 0, ord("ç"), 4)
    kev = parse_input(HeaderType.EVT_INPUT_KEYBOARD, bytes(k))
    assert isinstance(kev, KeyEvent) and kev.is_unicode and kev.char == ord("ç")
