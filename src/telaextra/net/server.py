"""Servidor TCP (porta 28252) e sessão de cada cliente.

Fluxo de uma sessão:
  1. cliente conecta e envia IDENTIFICATION (resolução, codec, nome, InstanceID);
  2. servidor aprova o cliente, cria a tela (monitor virtual ou espelho) e o
     pipeline H.264 no tamanho pedido;
  3. servidor envia VISIBILITY(1) e passa a enviar FRAMEBUFFER; o cliente
     confirma cada quadro com FLOW_CONTROL_ACK (controle de fluxo);
  4. PING (ECHO_REQUEST) a cada 2 s mantém vivo o watchdog do cliente (20 s);
  5. DISCONNECT ou queda de conexão encerram; a tela fica reservada por um
     período de graça para a reconexão do mesmo InstanceID.
"""

from __future__ import annotations

import asyncio
import collections
import logging
import time
from dataclasses import dataclass, field
from typing import Awaitable, Callable

from ..display.base import Backend, Display, DisplayError
from ..protocol import (
    HEADER_SIZE, ClientType, Compression, HeaderType, Identification, PingOption,
    ProtocolError, ServerDisconnectReason, StreamState, build_disconnect,
    build_framebuffer_header, build_ping, build_visibility, parse_header,
)
from ..video.pipeline import StreamSettings, VideoStream, available_encoders
from ..i18n import N_, tr
from .netutil import interface_for_local_ip, is_allowed_peer

log = logging.getLogger(__name__)

PING_INTERVAL = 2.0
IDENT_TIMEOUT = 10.0
ACK_STALL_TIMEOUT = 3.0


@dataclass
class ServerOptions:
    port: int = 28252
    bind: str = "0.0.0.0"
    allow_public: bool = False
    fps: int = 60
    bitrate_kbps: int = 8000
    quality: int = 75
    encoder: str = "auto"
    max_inflight: int = 0            # 0 = automático (1 no cabo, 2-3 em Wi-Fi); >0 = fixo
    max_queue: int = 6
    reconnect_grace_s: float = 30.0
    max_width: int = 4096            # limite do H.264 nível 5.1 / VA-API
    max_height: int = 4096
    max_pixels: int = 4096 * 2304
    resolution: str = "auto"         # auto | 720p | 1080p | 1440p | 2160p
    scale: float = 1.0               # reduz a resolução pedida pelo cliente (ex.: 0.5)
    web_client: bool = True          # página http://IP:28252/ para navegadores
    codec: str = "auto"              # auto | h264 | mjpeg
    force_h264: bool = False         # H.264 mesmo se o app pedir JPEG (o app Android não prepara o decodificador nesse caso)
    mjpeg_devices: set = field(default_factory=set)  # InstanceIDs cujo decodificador H.264 falhou


@dataclass
class ClientInfo:
    session_id: int
    peer: str
    instance_id: str = ""
    device_name: str = ""
    os_name: str = ""
    width: int = 0
    height: int = 0
    state: str = "conectando"
    display_name: str = ""
    link: str = ""                 # wifi | usb | ethernet | local
    interface: str = ""
    connected_at: float = field(default_factory=time.time)
    stats: dict = field(default_factory=dict)


Approver = Callable[[ClientInfo], Awaitable[bool]]
BackendFactory = Callable[[], Backend]
InputHandler = Callable[["ClientSession", int, object], None]


RESOLUTION_PRESETS = {"720p": 720, "1080p": 1080, "1440p": 1440, "2160p": 2160}


def output_size(w: int, h: int, o: "ServerOptions") -> tuple[int, int]:
    """Tamanho do vídeo/tela para um aparelho de ``w``x``h``.

    Os perfis (720p, 1080p…) fixam o lado menor e mantêm o formato do aparelho
    (ex.: iPhone 1792x828 em 1080p -> 2338x1080); "auto" usa a resolução do
    aparelho. Depois aplica a escala opcional e os limites do codificador."""
    short = RESOLUTION_PRESETS.get(o.resolution)
    if short and min(w, h) > 0:
        f = short / min(w, h)
        w, h = round(w * f), round(h * f)
    scale = o.scale if 0 < o.scale <= 1 else 1.0
    w, h = w * scale, h * scale
    f = min(1.0, o.max_width / max(1, w), o.max_height / max(1, h),
            (o.max_pixels / max(1, w * h)) ** 0.5)
    w, h = int(w * f), int(h * f)
    return max(16, w - w % 2), max(16, h - h % 2)


def choose_codec(option: str, client_wants_h264: bool, force_h264: bool = False,
                 mjpeg_only: bool = False) -> str:
    """H.264 quando possível (bem mais leve para o aparelho decodificar); MJPEG quando
    escolhido, sem encoder H.264, ou se o decodificador do aparelho já falhou antes.

    O app processa cada quadro pelo formato indicado no próprio quadro, então o
    servidor pode mandar H.264 mesmo quando o app pediu JPEG (``force_h264``)."""
    if option == "mjpeg" or mjpeg_only or not available_encoders():
        return "mjpeg"
    if option == "h264" or client_wants_h264 or force_h264:
        return "h264"
    return "mjpeg"


class ClientSession:
    def __init__(self, server: "DisplayServer", reader: asyncio.StreamReader,
                 writer: asyncio.StreamWriter, session_id: int):
        self.server = server
        self.reader = reader
        self.writer = writer
        peer = writer.get_extra_info("peername") or ("?", 0)
        self.info = ClientInfo(session_id=session_id, peer=f"{peer[0]}:{peer[1]}")
        self.peer_ip = peer[0]
        local = writer.get_extra_info("sockname") or ("", 0)
        self.info.interface, self.info.link = interface_for_local_ip(local[0])
        # cabo USB com o app Android: não há endereço IP, o acesso é físico
        self.usb_port = writer.get_extra_info("usb_port")
        if self.usb_port:
            self.peer_ip = self.info.peer = f"cabo USB {self.usb_port}"
            self.info.interface, self.info.link = self.usb_port, "usb"
        self.ident: Identification | None = None
        self.display: Display | None = None
        self.stream: VideoStream | None = None
        self.loop = asyncio.get_running_loop()
        self.queue: collections.deque[tuple] = collections.deque()  # (dados, chave, faixa|None)
        self._last_strips: dict[int, bytes] = {}
        self._mjpeg_full = True
        self.inflight = 0
        self.waiting_keyframe = True
        self.last_ack = time.monotonic()
        self.last_send = 0.0
        self.paused = False
        self.closed = False
        self.frames_sent = 0
        self.acks = 0
        self.frames_dropped = 0
        self.overflows = 0
        self.inputs: dict[str, int] = {}
        self._encoding = 0
        self._last_gate = 0.0
        self._stream_errors: list[float] = []
        self._restarting = False
        self._send_times: collections.deque[tuple[float, bool]] = collections.deque()
        self.ack_ms: float | None = None
        self.base_ack_ms: float | None = None   # confirmação de quadros enviados sem fila
        self.enc_ms: float | None = None        # captura liberada -> quadro codificado
        self._gate_times: collections.deque[float] = collections.deque()
        self._last_accept = 0.0
        self.target_fps = 30
        self._rate_mark = (time.monotonic(), 0)
        self.send_fps = 0.0
        self.bytes_sent = 0
        self.rtt_ms: float | None = None
        self._ping_sent_at: float | None = None
        self._tasks: list[asyncio.Task] = []
        self.out_width = 0
        self.out_height = 0
        self.codec = "h264"

    # ------------------------------------------------------------------ util
    def _set_state(self, state: str) -> None:
        self.info.state = state
        self.server.notify("client-updated", self.info)

    async def _read_packet(self):
        raw = await self.reader.readexactly(HEADER_SIZE)
        header = parse_header(raw)
        payload = b""
        if header.payload_length:
            payload = await self.reader.readexactly(header.payload_length)
        return header, payload

    def _write(self, data: bytes) -> None:
        if not self.closed:
            self.writer.write(data)

    # ------------------------------------------------------------- ciclo
    async def run(self) -> None:
        try:
            if not self.usb_port and not is_allowed_peer(self.peer_ip,
                                                         self.server.options.allow_public):
                log.warning("conexão recusada de %s (fora da rede local)", self.peer_ip)
                return
            header, payload = await asyncio.wait_for(self._read_packet(), IDENT_TIMEOUT)
            if header.type != HeaderType.IDENTIFICATION:
                raise ProtocolError(f"primeiro pacote foi {header.type_name()}, esperado IDENTIFICATION")
            self.ident = Identification.parse(header, payload)
            i = self.ident
            self.info.instance_id = i.instance_id
            self.info.device_name = i.device_name or self.peer_ip
            self.info.os_name = i.os_name()
            self.info.width, self.info.height = i.width, i.height
            log.info("cliente %s via %s (%s): %s (%s, %s) v%d.%d %dx%d codec=%s fps=%d licença=%d",
                     self.info.peer, self.info.link, self.info.interface,
                     i.device_name, i.os_name(), i.client_type_name(),
                     i.version[0], i.version[1], i.width, i.height,
                     i.preferred_compression, i.fps, i.license_type)
            if i.client_type == ClientType.AUDIO:
                await self._run_audio_idle()
                return
            if i.client_type not in (ClientType.DISPLAY_MONITOR, ClientType.DISPLAY_MONITOR_WEB_BROWSER):
                raise ProtocolError(f"tipo de cliente não suportado: {i.client_type_name()}")
            o = self.server.options
            self.codec = choose_codec(o.codec, i.wants_h264, o.force_h264,
                                      i.instance_id in o.mjpeg_devices)
            if self.codec == "h264" and not i.wants_h264:
                log.info("o app pediu JPEG; enviando H.264 (mais leve). Se o aparelho não "
                         "decodificar, o servidor volta a JPEG automaticamente")
            if self.codec == "mjpeg":
                log.info("vídeo em MJPEG (pedido do cliente: %d, opção: %s, H.264 disponível: %s)",
                         i.preferred_compression, self.server.options.codec,
                         bool(available_encoders()))
            if i.width <= 0 or i.height <= 0:
                raise ProtocolError(tr("cliente não informou resolução"))
            self._set_state(N_("aguardando aprovação"))
            if not await self._wait_approval():
                log.info("cliente %s recusado", self.info.device_name)
                self._write(build_disconnect(ServerDisconnectReason.GRACEFUL))
                await self.writer.drain()
                return
            await self._start_display(i.width, i.height)
            self._write(build_visibility(True))
            await self.writer.drain()
            self._set_state(N_("transmitindo"))
            self._tasks.append(asyncio.create_task(self._ping_loop()))
            self._tasks.append(asyncio.create_task(self._flow_watchdog()))
            await self._receive_loop()
        except (asyncio.IncompleteReadError, ConnectionError) as e:
            log.info("cliente %s desconectou (%s) enviados=%d acks=%d", self.info.peer,
                     type(e).__name__, self.frames_sent, self.acks)
        except asyncio.TimeoutError:
            log.warning("cliente %s não se identificou a tempo", self.info.peer)
        except ProtocolError as e:
            log.warning("erro de protocolo com %s: %s", self.info.peer, e)
            self.server.notify("error", tr("Erro de protocolo com {aparelho}: {erro}",
                                                 aparelho=self.info.peer, erro=e))
        except DisplayError as e:
            log.error("falha ao criar a tela: %s", e)
            self.server.notify("error", tr("Não foi possível criar a tela: {erro}", erro=e))
            self._write(build_disconnect(ServerDisconnectReason.UNSPECIFIED))
        except Exception as e:  # noqa: BLE001
            log.exception("erro inesperado na sessão %s", self.info.peer)
            self.server.notify("error", tr("Erro inesperado: {erro}", erro=e))
        finally:
            await self.close()

    async def _wait_approval(self, timeout: float = 60.0) -> bool:
        """Pergunta ao usuário; enquanto isso, PINGs mantêm o watchdog do cliente vivo."""
        async def keepalive():
            while True:
                await asyncio.sleep(PING_INTERVAL)
                self._write(build_ping(PingOption.ECHO_REQUEST))
                await self.writer.drain()
        ka = asyncio.create_task(keepalive())
        try:
            return bool(await asyncio.wait_for(self.server.approve(self.info), timeout))
        except asyncio.TimeoutError:
            log.info("sem resposta à aprovação de %s em %.0fs", self.info.device_name, timeout)
            return False
        finally:
            ka.cancel()

    async def _run_audio_idle(self) -> None:
        """O cliente abre uma conexão de áudio separada; áudio não é suportado,
        então a conexão fica aberta e ociosa até o cliente fechá-la."""
        log.info("conexão de áudio de %s aceita (áudio não suportado, ociosa)", self.info.peer)
        self.info.state = N_("áudio (sem suporte)")
        while True:
            await self._read_packet()

    def _output_size(self, w: int, h: int) -> tuple[int, int]:
        return output_size(w, h, self.server.options)

    async def _start_display(self, w: int, h: int) -> None:
        out_w, out_h = self._output_size(w, h)
        fps = max(1, min(self.server.options.fps, self.ident.fps or 60))
        reserved = self.server.take_reserved(self.info.instance_id)
        if reserved is not None:
            log.info("reaproveitando a tela reservada de %s", self.info.device_name)
            self.display = reserved
            if (reserved.width, reserved.height) != (out_w, out_h) and reserved.kind == "extend":
                self.display = await reserved.resize(out_w, out_h)
        else:
            backend = self.server.backend_factory()
            self.display = await backend.create(out_w, out_h, self.info.device_name, fps)
        self.info.display_name = self.display.name
        self._start_stream(out_w, out_h, fps)

    def _start_stream(self, out_w: int, out_h: int, fps: int) -> None:
        o = self.server.options
        self.out_width, self.out_height = out_w, out_h
        self.target_fps = fps
        self._gate_times.clear()
        self._last_accept = 0.0
        # captura na taxa alvo: medido aqui, capturar ao dobro (60) não chega a 60 de fato
        # (~52, com buracos de até ~117 ms do servidor X) e deixa o ritmo menos regular
        capture_fps = fps
        if self.display and "ximagesrc" in self.display.source:
            import re
            self.display.source = re.sub(r"video/x-raw,framerate=\d+/1",
                                         f"video/x-raw,framerate={capture_fps}/1", self.display.source)
        settings = StreamSettings(out_w, out_h, fps, o.bitrate_kbps, o.encoder, quality=o.quality,
                                  codec=self.codec)
        self.stream = VideoStream(self.display.source, settings, self._on_frame_threadsafe,
                                  self._on_stream_error_threadsafe,
                                  letterbox=self.display.letterbox, gate=self._ready_for_frame)
        self.queue.clear()
        self.inflight = 0
        self._send_times.clear()
        self.waiting_keyframe = True
        self.display.extra["streamed"] = True
        self.stream.start()
        log.info("transmitindo %s (%dx%d) para %s em %dx%d@%d via %s",
                 self.display.name, self.display.width, self.display.height,
                 self.info.device_name, out_w, out_h, fps, self.stream.encoder_name)

    def _stop_stream(self) -> None:
        if self.stream:
            self.stream.stop()
            self.stream = None

    # ------------------------------------------------------------- vídeo
    def window(self) -> int:
        """Quadros que podem estar a caminho sem confirmação.

        Automático: o tempo de confirmação sem fila (rede + app) dividido pelo
        intervalo entre quadros. Cabo USB (~1 ms de rede) -> 1, menor atraso;
        Wi-Fi (6-30 ms + app) -> 2, para a espera da rede não cortar a fluidez."""
        fixed = self.server.options.max_inflight
        if fixed > 0:
            return fixed
        if self.base_ack_ms is None:
            return 1
        interval = 1000.0 / max(1, self.target_fps)
        # ciclo de um quadro (codificação + rede + app) mais meia folga para a variação
        # da captura do X; abaixo de meio intervalo, 1 quadro basta (atraso mínimo)
        cycle = self.base_ack_ms + (self.enc_ms or 0.0) + interval * 0.5
        return max(1, min(3, int(-(-cycle // interval))))

    def _ready_for_frame(self) -> bool:
        """Chamado pela thread do GStreamer antes de codificar cada captura."""
        if self.paused or self.closed:
            return False
        now = time.monotonic()
        if self._encoding and now - self._last_gate > 0.5:
            self._encoding = 0  # segurança: o encoder descartou algum quadro
        if not self.waiting_keyframe:
            # proteção contra rajadas (ex.: depois de uma trava do X): no máximo ~1 quadro
            # por intervalo, com tolerância para a variação natural da captura
            if now - self._last_accept < 0.3 / max(1, self.target_fps):
                return False
            if self.inflight + len(self.queue) + self._encoding >= self.window():
                return False
        self._encoding += 1
        self._last_gate = now
        self._last_accept = now
        self._gate_times.append(now)
        return True

    def _on_frame_threadsafe(self, data: bytes, key: bool) -> None:
        if not self.closed:
            self.loop.call_soon_threadsafe(self._enqueue, data, key)

    def _on_stream_error_threadsafe(self, text: str) -> None:
        if not self.closed:
            self.loop.call_soon_threadsafe(self._on_stream_error, text)

    def _on_stream_error(self, text: str) -> None:
        if self._restarting or self.closed:
            return
        now = time.monotonic()
        self._stream_errors = [t for t in self._stream_errors if now - t < 60] + [now]
        if len(self._stream_errors) <= 3 and self.display is not None and not self.closed:
            log.warning("falha no vídeo (%s); reiniciando o pipeline", text)
            self._sync_geometry()
            self._restart_stream()
            return
        self.server.notify("error", tr("Falha no vídeo de {aparelho}: {erro}",
                                             aparelho=self.info.device_name, erro=text))
        self._write(build_disconnect(ServerDisconnectReason.ENCODING_FAILED))
        self.writer.close()

    async def _yield_to_physical(self, monitor: str) -> None:
        """Um monitor físico precisa da saída que a tela virtual ocupa: libera a saída e
        passa este aparelho a espelhar a tela principal."""
        if self.closed or self.display is None or self.display.kind != "extend":
            return
        from ..display.mirror_x11 import MirrorX11Backend
        msg = tr("Monitor físico {monitor} conectado na mesma placa de vídeo: para não deixá-lo "
                 "sem sinal, a tela de {aparelho} passou a espelhar a tela principal. "
                 "Para estender junto com um monitor físico, ligue-o na porta HDMI do notebook "
                 "(placa NVIDIA) ou use a sessão Wayland.",
                 monitor=monitor, aparelho=self.info.device_name)
        log.warning(msg)
        self.server.notify("error", msg)
        fps = self.target_fps
        self._stop_stream()
        old, self.display = self.display, None
        await old.close()
        try:
            self.display = await MirrorX11Backend().create(self.out_width, self.out_height,
                                                           self.info.device_name, fps)
        except Exception as e:  # noqa: BLE001
            log.error("não foi possível espelhar: %s", e)
            await self.close(ServerDisconnectReason.UNSPECIFIED, keep_display=False)
            return
        self.info.display_name = self.display.name
        self._start_stream(self.out_width, self.out_height, fps)

    def _restart_stream(self) -> None:
        if self.display is not None and self.display.extra.get("single_use"):
            self._restarting = True
            self.loop.create_task(self._restart_stream_async())
            return
        fps = self.stream.settings.fps if self.stream else self.server.options.fps
        w, h = self.out_width, self.out_height
        self._stop_stream()
        try:
            self._start_stream(w, h, fps)
        except RuntimeError as e:
            self.loop.call_soon(self._on_stream_error, str(e))

    async def _restart_stream_async(self) -> None:
        """Telas que o GNOME descarta quando o vídeo para (Wayland) são recriadas."""
        fps = self.stream.settings.fps if self.stream else self.server.options.fps
        w, h = self.out_width, self.out_height
        self._stop_stream()
        try:
            await self._renew_display()
            if not self.closed:
                self._start_stream(w, h, fps)
        except Exception as e:  # noqa: BLE001
            log.error("não foi possível recriar a tela de %s: %s", self.info.device_name, e)
            self._restarting = False
            await self.close(ServerDisconnectReason.UNSPECIFIED, keep_display=False)
            return
        self._restarting = False

    async def _renew_display(self) -> None:
        """No Wayland o GNOME remove o monitor virtual (e o nó PipeWire) assim que o
        vídeo dele para; um vídeo novo precisa de um monitor novo."""
        d = self.display
        if d is None or not d.extra.get("single_use") or not d.extra.get("streamed"):
            return
        log.info("recriando a tela %s para %s", d.name, self.info.device_name)
        self.display = None
        self.display = await d.backend.resize(d, self.out_width or d.width,
                                              self.out_height or d.height)
        self.info.display_name = self.display.name

    def _sync_geometry(self) -> bool:
        """A tela mudou de lugar (rearranjo de monitores)? Primeiro o backend corrige o
        que o sistema estragou (modo/posição da tela virtual); depois a área capturada
        passa a seguir a posição atual."""
        d = self.display
        if d is None or d.backend is None:
            return False
        try:
            res = d.backend.enforce(d)
        except Exception:  # noqa: BLE001
            log.exception("falha ao corrigir a tela %s", d.name)
            res = None
        if isinstance(res, tuple) and res and res[0] == "yield":
            self.loop.call_soon_threadsafe(
                lambda: self.loop.create_task(self._yield_to_physical(res[1])))
            return False
        if d.extra.get("problem"):
            # o sistema alterou a tela virtual e a correção vem na próxima verificação:
            # não seguir a posição errada (ela pode estar sobre outro monitor)
            return False
        geom = d.backend.current_geometry(d)
        if geom is None or geom == (d.x, d.y, d.width, d.height):
            return False
        log.info("tela %s mudou de %s para %s; ajustando a captura", d.name,
                 (d.x, d.y, d.width, d.height), geom)
        d.set_region(*geom)
        return True

    def _enqueue(self, data: bytes, key: bool) -> None:
        self._encoding = max(0, self._encoding - 1)
        if self._gate_times:
            dt = (time.monotonic() - self._gate_times.popleft()) * 1000
            self.enc_ms = dt if self.enc_ms is None else self.enc_ms * 0.8 + dt * 0.2
        if self.closed or self.paused:
            return
        if self.codec == "mjpeg":
            self._enqueue_strips(data)
            self._pump()
            return
        if self.waiting_keyframe and not key:
            self.frames_dropped += 1
            return
        if key:
            self.waiting_keyframe = False
        self.queue.append((data, key, None))
        if len(self.queue) > self.server.options.max_queue:
            # rede ou cliente não acompanham: descarta tudo e recomeça num IDR
            self.overflows += 1
            self.frames_dropped += len(self.queue)
            self.queue.clear()
            self.waiting_keyframe = True
            if self.stream:
                self.stream.request_keyframe()
        self._pump()

    def _enqueue_strips(self, strips) -> None:
        """MJPEG: enfileira só as faixas que mudaram (JPEG idêntico = faixa igual).
        Uma faixa nova substitui a mesma faixa ainda não enviada."""
        full = self._mjpeg_full or self.waiting_keyframe
        for idx, (y0, y1, jpeg) in enumerate(strips):
            if not full and self._last_strips.get(idx) == jpeg:
                continue
            self._last_strips[idx] = jpeg
            stale = [it for it in self.queue if it[2] is not None and it[2][0] == idx]
            for it in stale:
                self.queue.remove(it)
                self.frames_dropped += 1
            self.queue.append((jpeg, True, (idx, y0, y1)))
        self._mjpeg_full = False
        self.waiting_keyframe = False

    def _pump(self) -> None:
        o = self.server.options
        now = time.monotonic()
        if self.acks == 0:
            stall = 0.5  # o app só confirma depois de preparar a tela: reenvia um IDR logo
        else:
            stall = ACK_STALL_TIMEOUT
        if self.inflight >= self.window() and now - self.last_ack > stall:
            if self.acks:
                log.warning("sem confirmação do cliente há %.1fs; reiniciando o fluxo",
                            now - self.last_ack)
            self._mjpeg_full = True
            self.inflight = 0
            self.queue.clear()
            self.waiting_keyframe = True
            self.last_ack = now
            if self.stream:
                self.stream.request_keyframe()
            return
        while self.queue and self.inflight < self.window() and not self.closed:
            data, _key, strip = self.queue.popleft()
            rect = (0, strip[1], self.out_width, strip[2]) if strip else None
            hdr = build_framebuffer_header(
                self.out_width, self.out_height, len(data),
                compression=Compression.MJPEG if self.codec == "mjpeg" else Compression.H264,
                quality=min(80, self.server.options.quality) if self.codec == "mjpeg"
                else self.server.options.quality, rect=rect)
            self._write(hdr)
            self._write(data)
            if self.inflight == 0:
                self.last_ack = now  # o prazo de travamento conta do 1º quadro sem ACK
            self._send_times.append((now, self.inflight == 0))
            self.inflight += 1
            self.frames_sent += 1
            self.bytes_sent += len(hdr) + len(data)
            self.last_send = now

    # ---------------------------------------------------------- recepção
    async def _receive_loop(self) -> None:
        while not self.closed:
            header, payload = await self._read_packet()
            t = header.type
            if t == HeaderType.FLOW_CONTROL_ACK:
                self.acks += 1
                self.inflight = max(0, self.inflight - 1)
                if self._send_times:
                    sent, idle = self._send_times.popleft()
                    dt = (time.monotonic() - sent) * 1000
                    self.ack_ms = dt if self.ack_ms is None else self.ack_ms * 0.9 + dt * 0.1
                    if idle:
                        b = self.base_ack_ms
                        self.base_ack_ms = dt if b is None else b * 0.8 + dt * 0.2
                self.last_ack = time.monotonic()
                self._pump()
            elif t == HeaderType.PING:
                if header.u32(12) == PingOption.ECHO_REPLY and self._ping_sent_at:
                    self.rtt_ms = (time.monotonic() - self._ping_sent_at) * 1000
                    self._ping_sent_at = None
            elif t == HeaderType.DISCONNECT:
                reason = header.i32(8)
                log.info("cliente %s pediu desconexão (motivo %d)", self.info.device_name, reason)
                if self.codec == "h264" and reason in (1, 2) and self.info.instance_id:
                    log.warning("o decodificador H.264 de %s falhou; próximas conexões em JPEG",
                                self.info.device_name)
                    self.server.options.mjpeg_devices.add(self.info.instance_id)
                    self.server.notify("decoder-failed", self.info)
                self.server.disconnect_requested(self)
                return
            elif t == HeaderType.IDENTIFICATION:
                await self._reidentify(Identification.parse(header, payload))
            elif t == HeaderType.ROTATION:
                log.info("rotação informada pelo cliente: %d", header.i32(8))
            elif t == HeaderType.EVT_DISPLAY_SETTINGS:
                self._set_paused(header.i32(8) == StreamState.PAUSE)
            elif t in (HeaderType.EVT_INPUT_MOUSE, HeaderType.EVT_INPUT_KEYBOARD,
                       HeaderType.EVT_INPUT_TOUCH, HeaderType.EVT_INPUT_PEN):
                name = header.type_name().replace("EVT_INPUT_", "").lower()
                if name not in self.inputs:
                    log.info("primeiro evento de entrada '%s' de %s: %s", name,
                             self.info.device_name, header.raw[8:40].hex())
                self.inputs[name] = self.inputs.get(name, 0) + 1
                self.server.handle_input(self, t, header, payload)
            else:
                log.info("pacote não tratado: %s (len=%d) %s", header.type_name(),
                         header.payload_length, header.raw[:48].hex())

    async def _reidentify(self, ident: Identification) -> None:
        if not ident.width or not ident.height:
            return
        new_size = self._output_size(ident.width, ident.height)
        if new_size == (self.out_width, self.out_height):
            if self.stream:
                self.stream.request_keyframe()
            return
        log.info("cliente mudou a resolução para %dx%d", ident.width, ident.height)
        self.ident.resolutions = ident.resolutions
        self.info.width, self.info.height = ident.width, ident.height
        self._stop_stream()
        if self.display and self.display.kind == "extend":
            self.display = await self.display.resize(*new_size)
        else:
            await self._renew_display()
        fps = max(1, min(self.server.options.fps, self.ident.fps or 60))
        self._start_stream(*new_size, fps)
        self.server.notify("client-updated", self.info)

    def _set_paused(self, paused: bool) -> None:
        if paused == self.paused:
            return
        self.paused = paused
        log.info("cliente %s pausou a transmissão" if paused else "cliente %s retomou a transmissão",
                 self.info.device_name)
        self.queue.clear()
        self.inflight = 0
        self.waiting_keyframe = True
        if not paused and self.stream:
            self.stream.request_keyframe()
        self._set_state(N_("pausado") if paused else N_("transmitindo"))

    async def _flow_watchdog(self) -> None:
        """Com o portão fechado nenhum quadro novo chega; verifica travamentos aqui.
        A cada segundo confere também se a tela mudou de lugar no desktop."""
        n = 0
        while not self.closed:
            await asyncio.sleep(0.25)
            self._pump()
            n += 1
            if n % 4 == 0 and self.display is not None:
                changed = await asyncio.to_thread(self._sync_geometry)
                if changed and not self.closed:
                    self._restart_stream()

    async def _ping_loop(self) -> None:
        n = 0
        while not self.closed:
            await asyncio.sleep(PING_INTERVAL)
            t, f = self._rate_mark
            now = time.monotonic()
            self.send_fps = (self.frames_sent - f) / max(1e-6, now - t)
            self._rate_mark = (now, self.frames_sent)
            n += 1
            if n % 5 == 1:
                s = self.stats()
                log.info("stats %s: enviados=%d acks=%d descartados=%d congest=%d emvoo=%d fila=%d "
                         "qps_enviados=%.1f/%d kbps=%.0f rtt=%s ms envio->ack=%s ms codificação=%s ms janela=%d capturas_puladas=%s entrada=%s",
                         self.info.device_name,
                         self.frames_sent, self.acks, self.frames_dropped, self.overflows, self.inflight,
                         len(self.queue), self.send_fps, self.target_fps, s.get("send_kbps", 0),
                         s.get("rtt_ms"), round(self.ack_ms, 1) if self.ack_ms is not None else None,
                         round(self.enc_ms, 1) if self.enc_ms is not None else None,
                         self.window(), s.get("gated"), self.inputs or "-")
            self._ping_sent_at = time.monotonic()
            self._write(build_ping(PingOption.ECHO_REQUEST))
            try:
                await self.writer.drain()
            except ConnectionError:
                return
            self._pump()
            self.info.stats = self.stats()
            self.server.notify("stats", self.info)

    def stats(self) -> dict:
        s = self.stream.stats() if self.stream else {}
        dt = max(1e-6, time.time() - self.info.connected_at)
        return {**s, "frames_sent": self.frames_sent, "frames_dropped": self.frames_dropped,
                "overflows": self.overflows, "inputs": dict(self.inputs),
                "send_fps": round(self.send_fps, 1), "target_fps": self.target_fps,
                "send_kbps": round(self.bytes_sent * 8 / 1000 / dt, 1),
                "rtt_ms": round(self.rtt_ms, 1) if self.rtt_ms is not None else None,
                "ack_ms": round(self.ack_ms, 1) if self.ack_ms is not None else None,
                "width": self.out_width, "height": self.out_height}

    async def close(self, reason: int | None = None, keep_display: bool = True) -> None:
        if self.closed:
            return
        self.closed = True
        for t in self._tasks:
            t.cancel()
        self._stop_stream()
        try:
            if reason is not None:
                self.writer.write(build_disconnect(reason))
                await asyncio.wait_for(self.writer.drain(), 1)
            self.writer.close()
        except Exception:  # noqa: BLE001
            pass
        if self.display:
            # no Wayland não adianta reservar: o GNOME já removeu o monitor junto com o vídeo
            if (keep_display and self.info.instance_id and self.display.kind == "extend"
                    and not self.display.extra.get("single_use")):
                self.server.reserve_display(self.info.instance_id, self.display)
            else:
                await self.display.close()
            self.display = None
        self.info.state = N_("desconectado")
        self.server.session_closed(self)


class DisplayServer:
    """Aceita conexões e mantém as sessões ativas."""

    def __init__(self, options: ServerOptions, backend_factory: BackendFactory,
                 approver: Approver | None = None,
                 notify: Callable[[str, object], None] | None = None):
        self.options = options
        self.backend_factory = backend_factory
        self._approver = approver
        self._notify = notify
        self.sessions: dict[int, ClientSession] = {}
        self._next_id = 1
        self._server: asyncio.base_events.Server | None = None
        self._reserved: dict[str, tuple[Display, asyncio.TimerHandle]] = {}
        self.input_handler: Callable | None = None

    def notify(self, event: str, data: object) -> None:
        if self._notify:
            try:
                self._notify(event, data)
            except Exception:  # noqa: BLE001
                log.exception("falha ao notificar %s", event)

    async def approve(self, info: ClientInfo) -> bool:
        if self._approver is None:
            return True
        return await self._approver(info)

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._on_client, self.options.bind,
                                                  self.options.port, reuse_address=True)
        log.info("servidor ouvindo em %s:%d", self.options.bind, self.options.port)

    async def _on_client(self, reader, writer) -> None:
        sock = writer.get_extra_info("socket")
        if sock is not None:
            import socket
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        peer = writer.get_extra_info("peername") or ("?", 0)
        if not is_allowed_peer(peer[0], self.options.allow_public):
            log.warning("conexão recusada de %s (fora da rede local)", peer[0])
            writer.close()
            return
        try:
            first = await asyncio.wait_for(reader.readexactly(4), IDENT_TIMEOUT)
        except (asyncio.TimeoutError, asyncio.IncompleteReadError, ConnectionError):
            writer.close()
            return
        from .web import PrefixedReader, handle_http
        pr = PrefixedReader(first, reader)
        if first == b"GET ":
            if self.options.web_client:
                await handle_http(pr, writer, self._run_session)
            else:
                writer.close()
            return
        await self._run_session(pr, writer)

    async def run_usb_session(self, reader, writer) -> None:
        """Sessão aberta pelo cabo USB (ver ``net/usb.py``)."""
        await self._run_session(reader, writer)

    async def _run_session(self, reader, writer) -> None:
        sid = self._next_id
        self._next_id += 1
        sess = ClientSession(self, reader, writer, sid)
        self.sessions[sid] = sess
        self.notify("client-connected", sess.info)
        await sess.run()

    def session_closed(self, sess: ClientSession) -> None:
        self.sessions.pop(sess.info.session_id, None)
        self.notify("client-disconnected", sess.info)

    def disconnect_requested(self, sess: ClientSession) -> None:
        # saída voluntária: não reserva a tela
        if sess.display and sess.info.instance_id:
            sess.info.instance_id = ""

    def handle_input(self, sess: ClientSession, t: int, header, payload: bytes) -> None:
        if self.input_handler:
            try:
                self.input_handler(sess, t, header, payload)
            except Exception:  # noqa: BLE001
                log.exception("falha ao processar entrada")

    def reserve_display(self, instance_id: str, display: Display) -> None:
        loop = asyncio.get_running_loop()
        old = self._reserved.pop(instance_id, None)
        if old:
            old[1].cancel()
            loop.create_task(old[0].close())
        handle = loop.call_later(self.options.reconnect_grace_s,
                                 lambda: loop.create_task(self._expire(instance_id)))
        self._reserved[instance_id] = (display, handle)
        log.info("tela %s reservada por %.0fs para reconexão", display.name,
                 self.options.reconnect_grace_s)

    def take_reserved(self, instance_id: str) -> Display | None:
        if not instance_id:
            return None
        item = self._reserved.pop(instance_id, None)
        if not item:
            return None
        item[1].cancel()
        return item[0]

    async def _expire(self, instance_id: str) -> None:
        item = self._reserved.pop(instance_id, None)
        if item:
            log.info("tempo de reconexão esgotado; removendo a tela %s", item[0].name)
            await item[0].close()

    async def stop(self) -> None:
        server, self._server = self._server, None
        if server:
            server.close()  # para de aceitar conexões
        # no Python 3.12 wait_closed() espera as conexões ativas: encerre-as antes
        for sess in list(self.sessions.values()):
            await sess.close(ServerDisconnectReason.GRACEFUL, keep_display=False)
        if server:
            try:
                await asyncio.wait_for(server.wait_closed(), 3)
            except asyncio.TimeoutError:
                log.warning("conexões não fecharam a tempo; seguindo o encerramento")
        for iid in list(self._reserved):
            disp, handle = self._reserved.pop(iid)
            handle.cancel()
            await disp.close()
