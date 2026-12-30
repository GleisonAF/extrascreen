"""Constantes numéricas do protocolo (valores observados no cliente 2.1.37)."""

from enum import IntEnum

__all__ = [
    "PORT", "HEADER_SIZE", "IDENT_PAYLOAD_SIZE", "ANNOUNCE_SIZE",
    "PROTOCOL_VERSION_MAJOR", "PROTOCOL_VERSION_MINOR", "DISCOVERY_QUERY",
    "HeaderType", "ClientType", "OsType", "ServerOsType", "Compression",
    "JpegSubsampling", "PingOption", "StreamState", "ClientDisconnectReason",
    "ServerDisconnectReason", "LicenseType", "ServerFlags",
]

PORT = 28252                    # TCP (sessão) e UDP (descoberta)
HEADER_SIZE = 128               # todo pacote começa com um cabeçalho fixo
IDENT_PAYLOAD_SIZE = 334        # dados que seguem a IDENTIFICATION inicial
ANNOUNCE_SIZE = 308             # resposta UDP de descoberta
PROTOCOL_VERSION_MAJOR = 4
PROTOCOL_VERSION_MINOR = 8
DISCOVERY_QUERY = b"SPACEDESK-NET-CLIENT\x00"


class HeaderType(IntEnum):
    IDENTIFICATION = 0
    PING = 1
    FRAMEBUFFER = 2
    VISIBILITY = 3
    DISPLAY_SETTINGS = 4
    UNUSED_01 = 5
    EVT_DISPLAY_SETTINGS = 6
    FLOW_CONTROL_ACK = 7
    DISCONNECT = 8
    ROTATION = 9
    EVT_INPUT_MOUSE = 10
    EVT_INPUT_KEYBOARD = 11
    EVT_INPUT_TOUCH = 12
    EVT_INPUT_PEN = 13
    AUDIO = 14


class ClientType(IntEnum):
    DISPLAY_MONITOR = 0
    DISPLAY_MONITOR_WEB_BROWSER = 1
    RESERVED_01 = 2
    AUDIO = 3


class OsType(IntEnum):
    UNKNOWN = 0
    WINDOWS_NATIVE = 1
    WINDOWS_UWP = 2
    ANDROID = 3
    IOS = 4


class ServerOsType(IntEnum):
    UNKNOWN = 0
    WINDOWS_SERVER_R2_2008 = 1
    WINDOWS_7 = 2
    WINDOWS_SERVER_2012 = 3
    WINDOWS_8_0 = 4
    WINDOWS_SERVER_R2_2012 = 5
    WINDOWS_8_1 = 6
    WINDOWS_SERVER_2016 = 7
    WINDOWS_10 = 8
    WINDOWS_SERVER_2022 = 9
    WINDOWS_11 = 10
    MACOS = 11


class Compression(IntEnum):
    OFF = 0
    YUV_PLAIN = 1
    UNUSED_01 = 2
    MJPEG = 3
    H264 = 4
    CHOOSE_BEST = 5


class JpegSubsampling(IntEnum):
    S444 = 0
    S422 = 1
    S420 = 2
    GRAY = 3
    S440 = 4
    S411 = 5


class PingOption(IntEnum):
    LEGACY = 0
    ECHO_REQUEST = 1
    ECHO_REPLY = 2


class StreamState(IntEnum):
    UNDEFINED = 0
    PAUSE = 1
    PLAY = 2


class ClientDisconnectReason(IntEnum):
    GRACEFUL = 0
    DECODER_INIT_FAILED = 1
    DECODING_FAILED = 2


class ServerDisconnectReason(IntEnum):
    GRACEFUL = 0
    NO_MEMORY = 1
    UNSPECIFIED = 2
    ENCODER_INIT_FAILED = 3
    ENCODING_FAILED = 4


class LicenseType(IntEnum):
    NONE = 0
    NONCOMMERCIAL_BASIC = 1
    NONCOMMERCIAL_ADVANCED = 2
    BUSINESS_ANDROID = 3
    BUSINESS_WINDOWS_UWP = 4
    BUSINESS_IOS = 5


class ServerFlags:
    """Bits do campo de capacidades no anúncio de descoberta."""

    PEN = 0x03          # o cliente exige os dois bits para liberar a caneta
    FEATURE_8 = 0x08    # exigido por outra verificação de recurso do cliente
    ENCRYPTION = 0x10   # cliente passa a usar TLS 1.3 com PSK (senha)
