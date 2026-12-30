"""Codificação e decodificação das mensagens da sessão TCP.

Todo pacote tem um cabeçalho de 128 bytes em little-endian:
offset 0 = tipo (HeaderType), offset 4 = tamanho dos dados que seguem.
Os demais campos dependem do tipo; os offsets estão documentados abaixo e em
docs/PROTOCOLO.md.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field

from .constants import (
    HEADER_SIZE, IDENT_PAYLOAD_SIZE, PROTOCOL_VERSION_MAJOR, PROTOCOL_VERSION_MINOR,
    ClientType, Compression, HeaderType, JpegSubsampling, LicenseType, OsType,
    PingOption, ServerDisconnectReason,
)

__all__ = [
    "ProtocolError", "Header", "Identification", "parse_header",
    "build_visibility", "build_framebuffer_header", "build_ping",
    "build_disconnect", "build_display_settings", "build_identification",
    "build_flow_control_ack", "build_rotation", "build_evt_display_settings",
    "MAX_PAYLOAD",
]

MAX_PAYLOAD = 64 * 1024 * 1024  # proteção contra tamanhos absurdos vindos da rede


class ProtocolError(Exception):
    pass


def _i32(buf: bytes | bytearray, off: int) -> int:
    return struct.unpack_from("<i", buf, off)[0]


def _u32(buf: bytes | bytearray, off: int) -> int:
    return struct.unpack_from("<I", buf, off)[0]


def _u16(buf: bytes | bytearray, off: int) -> int:
    return struct.unpack_from("<H", buf, off)[0]


@dataclass
class Header:
    raw: bytes

    @property
    def type(self) -> int:
        return _i32(self.raw, 0)

    @property
    def payload_length(self) -> int:
        return _i32(self.raw, 4)

    def i32(self, off: int) -> int:
        return _i32(self.raw, off)

    def u32(self, off: int) -> int:
        return _u32(self.raw, off)

    def u16(self, off: int) -> int:
        return _u16(self.raw, off)

    def f32(self, off: int) -> float:
        return struct.unpack_from("<f", self.raw, off)[0]

    def type_name(self) -> str:
        try:
            return HeaderType(self.type).name
        except ValueError:
            return f"DESCONHECIDO({self.type})"


def parse_header(raw: bytes) -> Header:
    if len(raw) != HEADER_SIZE:
        raise ProtocolError(f"cabeçalho com {len(raw)} bytes (esperado {HEADER_SIZE})")
    h = Header(bytes(raw))
    if h.payload_length < 0 or h.payload_length > MAX_PAYLOAD:
        raise ProtocolError(f"tamanho de dados inválido: {h.payload_length}")
    return h


def _new_header(t: HeaderType, payload_length: int = 0) -> bytearray:
    buf = bytearray(HEADER_SIZE)
    struct.pack_into("<ii", buf, 0, int(t), payload_length)
    return buf


def _utf16_field(data: bytes) -> str:
    """Decodifica UTF-16LE terminado em NUL (os campos são preenchidos com zeros)."""
    chars = []
    for i in range(0, len(data) - 1, 2):
        code = data[i] | (data[i + 1] << 8)
        if code == 0:
            break
        chars.append(chr(code))
    return "".join(chars).strip()


# ---------------------------------------------------------------- cliente -> servidor

@dataclass
class Identification:
    """IDENTIFICATION enviada pelo cliente logo após conectar.

    Offsets do cabeçalho: 8 versão maior, 12 versão menor, 16 tipo de cliente,
    20 sistema, 24 compressão base (sempre MJPEG), 28 subamostragem JPEG,
    32 qualidade, 36 (u16) compressão preferida, 38 (u16) reservado = 1,
    44 (u16) fps máximo, 46 (u16) opções, 48 número de resoluções,
    52 larguras[9], 88 alturas[9], 124 licença.
    Dados (334 bytes): 0..78 InstanceID, 78..334 nome do aparelho (UTF-16LE).
    """

    version: tuple[int, int]
    client_type: int
    os_type: int
    jpeg_subsampling: int
    quality: int
    preferred_compression: int
    fps: int
    options: int
    resolutions: list[tuple[int, int]]
    license_type: int
    instance_id: str = ""
    device_name: str = ""
    has_payload: bool = True
    extra: dict = field(default_factory=dict)

    @property
    def width(self) -> int:
        return self.resolutions[0][0] if self.resolutions else 0

    @property
    def height(self) -> int:
        return self.resolutions[0][1] if self.resolutions else 0

    @property
    def wants_h264(self) -> bool:
        return self.preferred_compression in (Compression.H264, Compression.CHOOSE_BEST)

    def os_name(self) -> str:
        try:
            return OsType(self.os_type).name
        except ValueError:
            return f"OS{self.os_type}"

    def client_type_name(self) -> str:
        try:
            return ClientType(self.client_type).name
        except ValueError:
            return f"TIPO{self.client_type}"

    @classmethod
    def parse(cls, header: Header, payload: bytes | None) -> "Identification":
        if header.type != HeaderType.IDENTIFICATION:
            raise ProtocolError("pacote não é IDENTIFICATION")
        count = max(0, min(9, header.i32(48)))
        res = []
        for i in range(count):
            w, h = header.i32(52 + 4 * i), header.i32(88 + 4 * i)
            if w > 0 and h > 0:
                res.append((w, h))
        ident = cls(
            version=(header.i32(8), header.i32(12)),
            client_type=header.i32(16),
            os_type=header.i32(20),
            jpeg_subsampling=header.i32(28),
            quality=header.i32(32),
            preferred_compression=header.u16(36),
            fps=header.u16(44),
            options=header.u16(46),
            resolutions=res,
            license_type=header.i32(124),
            has_payload=bool(payload),
        )
        if payload:
            if len(payload) < IDENT_PAYLOAD_SIZE:
                raise ProtocolError(f"dados de identificação curtos: {len(payload)} bytes")
            ident.instance_id = _utf16_field(payload[0:78])
            ident.device_name = _utf16_field(payload[78:334])
        return ident


def build_identification(width: int, height: int, *, instance_id: str = "{teste}",
                         device_name: str = "cliente-teste",
                         client_type: int = ClientType.DISPLAY_MONITOR,
                         os_type: int = OsType.ANDROID,
                         compression: int = Compression.CHOOSE_BEST,
                         fps: int = 60, quality: int = 60,
                         with_payload: bool = True) -> bytes:
    """Monta uma IDENTIFICATION como o cliente oficial (usado pelo cliente de teste)."""
    h = _new_header(HeaderType.IDENTIFICATION, IDENT_PAYLOAD_SIZE if with_payload else 0)
    struct.pack_into("<iiii", h, 8, PROTOCOL_VERSION_MAJOR, PROTOCOL_VERSION_MINOR,
                     int(client_type), int(os_type))
    struct.pack_into("<iii", h, 24, int(Compression.MJPEG), int(JpegSubsampling.S420), quality)
    struct.pack_into("<HH", h, 36, int(compression), 1)
    struct.pack_into("<HH", h, 44, fps, 4)
    struct.pack_into("<i", h, 48, 1)
    struct.pack_into("<i", h, 52, width)
    struct.pack_into("<i", h, 88, height)
    struct.pack_into("<i", h, 124, int(LicenseType.NONCOMMERCIAL_BASIC))
    if not with_payload:
        return bytes(h)
    payload = bytearray(IDENT_PAYLOAD_SIZE)
    iid = instance_id.encode("utf-16-le")[:78]
    payload[0:len(iid)] = iid
    name = device_name.encode("utf-16-le")[:256]
    payload[78:78 + len(name)] = name
    return bytes(h) + bytes(payload)


def build_flow_control_ack() -> bytes:
    return bytes(_new_header(HeaderType.FLOW_CONTROL_ACK))


def build_rotation(orientation: int) -> bytes:
    h = _new_header(HeaderType.ROTATION)
    struct.pack_into("<i", h, 8, orientation)
    return bytes(h)


def build_evt_display_settings(stream_state: int) -> bytes:
    h = _new_header(HeaderType.EVT_DISPLAY_SETTINGS)
    struct.pack_into("<i", h, 8, stream_state)
    return bytes(h)


# ---------------------------------------------------------------- servidor -> cliente

def build_visibility(visible: bool) -> bytes:
    h = _new_header(HeaderType.VISIBILITY)
    struct.pack_into("<i", h, 8, 1 if visible else 0)
    return bytes(h)


def build_ping(option: PingOption = PingOption.ECHO_REQUEST) -> bytes:
    h = _new_header(HeaderType.PING)
    struct.pack_into("<I", h, 12, int(option))
    return bytes(h)


def build_disconnect(reason: int = ServerDisconnectReason.GRACEFUL) -> bytes:
    h = _new_header(HeaderType.DISCONNECT)
    struct.pack_into("<I", h, 8, int(reason))
    return bytes(h)


def build_display_settings() -> bytes:
    return bytes(_new_header(HeaderType.DISPLAY_SETTINGS))


def build_framebuffer_header(width: int, height: int, payload_length: int, *,
                             compression: int = Compression.H264,
                             quality: int = 80,
                             subsampling: int = JpegSubsampling.S420,
                             rect: tuple[int, int, int, int] | None = None,
                             more_fragments: bool = False) -> bytes:
    """FRAMEBUFFER: 8 largura, 12 altura, 16 pitch, 20 formato, 24..36 retângulo
    (x1, y1, x2, y2), 40 compressão, 44 subamostragem, 48 qualidade (1..100),
    64 fragmento (1 = há mais partes do mesmo quadro)."""
    h = _new_header(HeaderType.FRAMEBUFFER, payload_length)
    x1, y1, x2, y2 = rect if rect else (0, 0, width, height)
    struct.pack_into("<iiii", h, 8, width, height, width * 4, 7)
    struct.pack_into("<iiii", h, 24, x1, y1, x2, y2)
    struct.pack_into("<iii", h, 40, int(compression), int(subsampling), max(1, min(100, quality)))
    struct.pack_into("<i", h, 64, 1 if more_fragments else 0)
    return bytes(h)
