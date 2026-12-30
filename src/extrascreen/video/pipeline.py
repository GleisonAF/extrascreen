"""Pipelines GStreamer: captura -> escala -> H.264 (Annex-B, 1 slice por quadro) -> appsink.

O cliente oficial entrega ao decodificador apenas a primeira slice de cada
quadro e lê SPS/PPS do próprio quadro, por isso:
  * cada buffer de saída é uma access unit completa (alignment=au);
  * SPS/PPS são repetidos em todo IDR (config-interval=-1);
  * o encoder é configurado para uma única slice por quadro.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from typing import Callable

import gi

gi.require_version("Gst", "1.0")
from gi.repository import Gst  # noqa: E402

from ..i18n import tr  # noqa: E402

log = logging.getLogger(__name__)
_gst_ready = False


def gst_init() -> None:
    global _gst_ready
    if not _gst_ready:
        Gst.init(None)
        _gst_ready = True


def has_element(name: str) -> bool:
    gst_init()
    return Gst.ElementFactory.find(name) is not None


def _vaapi_usable() -> bool:
    """vaapih264enc pode estar instalado mas sem driver; testa um quadro de verdade."""
    if not has_element("vaapih264enc"):
        return False
    try:
        p = Gst.parse_launch(
            "videotestsrc num-buffers=2 ! video/x-raw,width=320,height=240,framerate=30/1 "
            "! videoconvert ! vaapih264enc ! fakesink")
        p.set_state(Gst.State.PLAYING)
        msg = p.get_bus().timed_pop_filtered(5 * Gst.SECOND,
                                             Gst.MessageType.EOS | Gst.MessageType.ERROR)
        ok = msg is not None and msg.type == Gst.MessageType.EOS
        p.set_state(Gst.State.NULL)
        return ok
    except Exception:  # noqa: BLE001
        return False


_encoder_cache: dict[str, bool] = {}


def refresh_encoders() -> list[str]:
    """Relê os plugins do GStreamer (ex.: depois de instalar codecs) e refaz a detecção."""
    gst_init()
    Gst.update_registry()
    _encoder_cache.clear()
    return available_encoders()


def available_encoders() -> list[str]:
    """Lista de encoders H.264 utilizáveis, em ordem de preferência."""
    gst_init()
    if "vaapi" not in _encoder_cache:
        _encoder_cache["vaapi"] = _vaapi_usable()
    encs = []
    if _encoder_cache["vaapi"]:
        encs.append("vaapi")
    if has_element("x264enc"):
        encs.append("x264")
    return encs


@dataclass
class StreamSettings:
    width: int
    height: int
    fps: int = 60
    bitrate_kbps: int = 8000
    encoder: str = "auto"           # auto | vaapi | x264
    quality: int = 75               # 1..100 (usado como QP no VA-API, que aqui só aceita CQP)
    codec: str = "h264"             # h264 | mjpeg
    mjpeg_strips: int = 4           # faixas horizontais codificadas em paralelo (MJPEG)
    keyframe_interval_s: int = 4


def strip_rows(height: int, n: int) -> list[tuple[int, int]]:
    """Divide a altura em n faixas com bordas múltiplas de 16 (bloco do JPEG 4:2:0)."""
    n = max(1, n)
    step = max(16, (height // n) // 16 * 16)
    rows, y = [], 0
    for i in range(n):
        y1 = height if i == n - 1 else min(height, y + step)
        if y1 <= y:
            break
        rows.append((y, y1))
        y = y1
    return rows


def quality_to_qp(quality: int) -> int:
    """Qualidade 1..100 -> QP H.264 (100 = 14, 75 = 23, 1 = 40)."""
    q = max(1, min(100, int(quality)))
    return round(40 - (q - 1) * 26 / 99)


def encoder_fragment(s: StreamSettings) -> tuple[str, str, str]:
    encs = available_encoders()
    enc = s.encoder
    if enc == "auto" or enc not in encs:
        if enc not in ("auto",) and enc not in encs:
            log.warning("encoder %s indisponível, usando o automático", enc)
        enc = encs[0] if encs else ""
    if not enc:
        raise RuntimeError(tr("nenhum encoder H.264 disponível (instale gstreamer1.0-plugins-ugly)"))
    gop = max(1, s.fps * s.keyframe_interval_s)
    if enc == "vaapi":
        frag = (f"videoconvert ! video/x-raw,format=NV12 ! "
                f"vaapih264enc name=enc rate-control=cqp init-qp={quality_to_qp(s.quality)} "
                f"keyframe-period={gop} max-bframes=0 num-slices=1 quality-level=7")
        profile = "constrained-baseline"  # sem reordenação: o MediaCodec do Android entrega cada quadro na hora
    else:
        frag = (f"videoconvert ! video/x-raw,format=I420 ! "
                f"x264enc name=enc tune=zerolatency speed-preset=ultrafast "
                f"bitrate={s.bitrate_kbps} vbv-buf-capacity=200 key-int-max={gop} "
                f"sliced-threads=false threads=4 byte-stream=true "
                f"option-string=slices=1:sliced-threads=0")
        profile = "constrained-baseline"
    return enc, frag, profile


FrameCallback = Callable[[bytes, bool], None]
ErrorCallback = Callable[[str], None]


class VideoStream:
    """Executa um pipeline e entrega cada access unit H.264 ao callback."""

    def __init__(self, source: str, settings: StreamSettings, on_frame: FrameCallback,
                 on_error: ErrorCallback | None = None, *, letterbox: bool = True,
                 gate: Callable[[], bool] | None = None):
        """``gate``: chamado a cada quadro capturado; se devolver False o quadro é
        descartado ANTES de codificar (o cliente ainda não terminou o anterior).
        Assim nunca se acumulam quadros já codificados e a imagem enviada é
        sempre a mais recente — menor atraso."""
        gst_init()
        self.gate = gate
        self.gated = 0
        self.settings = settings
        self.on_frame = on_frame
        self.on_error = on_error
        s = settings
        self.strips: list[tuple[int, int]] = []
        self._pending: dict[int, list] = {}
        if s.codec == "mjpeg":
            # JPEG em faixas: cada faixa é codificada numa thread própria e o servidor
            # envia só as que mudaram (o app desenha cada uma na sua posição)
            self.encoder_name = "jpeg"
            q = max(1, min(80, s.quality))  # acima de ~80 o JPEG cresce muito sem ganho visível
            self.strips = strip_rows(s.height, s.mjpeg_strips)
            branches = "".join(
                f"t. ! queue max-size-buffers=2 ! videocrop top={y0} bottom={s.height - y1} ! "
                f"jpegenc quality={q} ! appsink name=strip{i} emit-signals=true sync=false "
                f"max-buffers=2 drop=false "
                for i, (y0, y1) in enumerate(self.strips))
            enc_out = f"videoconvert ! video/x-raw,format=I420 ! tee name=t {branches}"
        else:
            self.encoder_name, enc, profile = encoder_fragment(settings)
            enc_out = None
        # h264parse (plugins-bad) só reforça SPS/PPS; x264enc e vaapih264enc já
        # repetem os cabeçalhos em cada IDR quando ele não está instalado.
        parse = "h264parse config-interval=-1 ! " if has_element("h264parse") else ""
        if enc_out is None:
            enc_out = (f"{enc} ! video/x-h264,profile={profile},stream-format=byte-stream,alignment=au ! "
                       f"{parse}")
        # sem videorate (ele retém um quadro para decidir a duração = +1 quadro de atraso);
        # a taxa vem das caps da fonte e o "gate" limita ao ritmo do cliente.
        self.description = (
            f"{source} ! queue leaky=downstream max-size-buffers=1 max-size-time=0 max-size-bytes=0 ! "
            f"videoscale add-borders={'true' if letterbox else 'false'} ! "
            f"video/x-raw,width={s.width},height={s.height},pixel-aspect-ratio=1/1 ! "
            f"identity name=gate ! "
            f"{enc_out}"
            + ("" if self.strips else
               "appsink name=sink emit-signals=true sync=false max-buffers=4 drop=false"))
        self.pipeline: Gst.Pipeline | None = None
        self._bus_thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.frames = 0
        self.bytes = 0
        self.started_at = 0.0
        self._strip_lock = threading.Lock()

    def start(self) -> None:
        log.info("pipeline: %s", self.description)
        self.pipeline = Gst.parse_launch(self.description)
        if self.strips:
            for i in range(len(self.strips)):
                self.pipeline.get_by_name(f"strip{i}").connect("new-sample", self._on_strip, i)
        else:
            self.pipeline.get_by_name("sink").connect("new-sample", self._on_sample)
        if self.gate is not None:
            self.pipeline.get_by_name("gate").get_static_pad("src").add_probe(
                Gst.PadProbeType.BUFFER, self._gate_probe)
        self._stop.clear()
        self._bus_thread = threading.Thread(target=self._watch_bus, name="gst-bus", daemon=True)
        self._bus_thread.start()
        ret = self.pipeline.set_state(Gst.State.PLAYING)
        if ret == Gst.StateChangeReturn.FAILURE:
            raise RuntimeError(tr("não foi possível iniciar o pipeline de vídeo"))
        self.started_at = time.monotonic()

    def _gate_probe(self, _pad, _info):
        try:
            if self.gate():
                return Gst.PadProbeReturn.OK
        except Exception:  # noqa: BLE001
            return Gst.PadProbeReturn.OK
        self.gated += 1
        return Gst.PadProbeReturn.DROP

    def _on_strip(self, sink, index: int) -> Gst.FlowReturn:
        """Junta as faixas do mesmo quadro (mesmo PTS) e entrega a lista completa."""
        sample = sink.emit("pull-sample")
        if sample is None:
            return Gst.FlowReturn.EOS
        buf = sample.get_buffer()
        ok, info = buf.map(Gst.MapFlags.READ)
        if not ok:
            return Gst.FlowReturn.ERROR
        try:
            data = bytes(info.data)
        finally:
            buf.unmap(info)
        done = None
        with self._strip_lock:
            parts = self._pending.setdefault(buf.pts, [None] * len(self.strips))
            parts[index] = data
            if all(p is not None for p in parts):
                done = parts
                del self._pending[buf.pts]
                # descarta quadros incompletos mais antigos (não deve acontecer)
                for old in [k for k in self._pending if k < buf.pts]:
                    del self._pending[old]
        if done is not None:
            self.frames += 1
            self.bytes += sum(len(p) for p in done)
            try:
                self.on_frame([(y0, y1, d) for (y0, y1), d in zip(self.strips, done)], True)
            except Exception:  # noqa: BLE001
                log.exception("erro ao entregar quadro")
        return Gst.FlowReturn.OK

    def _on_sample(self, sink) -> Gst.FlowReturn:
        sample = sink.emit("pull-sample")
        if sample is None:
            return Gst.FlowReturn.EOS
        buf = sample.get_buffer()
        ok, info = buf.map(Gst.MapFlags.READ)
        if not ok:
            return Gst.FlowReturn.ERROR
        try:
            data = bytes(info.data)
        finally:
            buf.unmap(info)
        key = not buf.has_flags(Gst.BufferFlags.DELTA_UNIT)
        self.frames += 1
        self.bytes += len(data)
        try:
            self.on_frame(data, key)
        except Exception:  # noqa: BLE001
            log.exception("erro ao entregar quadro")
        return Gst.FlowReturn.OK

    def _watch_bus(self) -> None:
        bus = self.pipeline.get_bus()
        while not self._stop.is_set():
            msg = bus.timed_pop_filtered(200 * Gst.MSECOND,
                                         Gst.MessageType.ERROR | Gst.MessageType.EOS
                                         | Gst.MessageType.WARNING)
            if msg is None:
                continue
            if msg.type == Gst.MessageType.WARNING:
                w, dbg = msg.parse_warning()
                now = time.monotonic()
                self._warn_count = getattr(self, "_warn_count", 0) + 1
                if now - getattr(self, "_warn_last", 0.0) > 5:
                    extra = f" (x{self._warn_count})" if self._warn_count > 1 else ""
                    log.warning("gstreamer: %s%s (%s)", w.message, extra, dbg)
                    self._warn_last, self._warn_count = now, 0
                continue
            if msg.type == Gst.MessageType.ERROR:
                err, dbg = msg.parse_error()
                text = f"{err.message} ({dbg})"
            else:
                text = tr("fim do fluxo de vídeo")
            log.error("pipeline parou: %s", text)
            if self.on_error:
                self.on_error(text)
            return

    def request_keyframe(self) -> None:
        if not self.pipeline or self.settings.codec == "mjpeg":
            return
        st = Gst.Structure.new_from_string(
            "GstForceKeyUnit, all-headers=(boolean)true, count=(uint)0")
        ev = Gst.Event.new_custom(Gst.EventType.CUSTOM_UPSTREAM, st)
        self.pipeline.get_by_name("sink").send_event(ev)

    def set_bitrate(self, kbps: int) -> None:
        if self.pipeline:
            enc = self.pipeline.get_by_name("enc")
            if enc is not None:
                enc.set_property("bitrate", int(kbps))
                self.settings.bitrate_kbps = int(kbps)

    def stop(self) -> None:
        self._stop.set()
        if self.pipeline:
            self.pipeline.set_state(Gst.State.NULL)
            self.pipeline = None
        if self._bus_thread and self._bus_thread is not threading.current_thread():
            self._bus_thread.join(timeout=2)

    def stats(self) -> dict:
        dt = max(1e-6, time.monotonic() - self.started_at) if self.started_at else 0
        return {"frames": self.frames, "bytes": self.bytes,
                "fps": self.frames / dt if dt else 0.0,
                "kbps": self.bytes * 8 / 1000 / dt if dt else 0.0,
                "encoder": self.encoder_name, "gated": self.gated}
