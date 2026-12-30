"""Conexão pelo cabo USB com o app Android (Android Open Accessory, AOA).

O app do spacedesk não tem um botão "conectar pelo cabo": ele abre a sessão USB
sozinho quando o Android informa que o computador é um *acessório* chamado
"spacedesk". Quem precisa se apresentar assim é o computador:

  1. procurar aparelhos Android no barramento (sysfs, sem abrir nada);
  2. enviar os pedidos de controle do AOA (51 versão, 52 textos, 53 iniciar);
  3. o aparelho se reconecta como 18d1:2d0x, com um par de endpoints *bulk*;
  4. por esse par passam os mesmos pacotes da sessão TCP.

Diferenças em relação ao TCP, observadas no app 2.1.37 e no driver do Android:

* o driver entrega uma transferência por leitura e **descarta** o que passar do
  tamanho lido. O app lê 128 bytes de cabeçalho e depois os dados, então cada um
  segue em transferências próprias, nunca juntos;
* o app envia duas IDENTIFICATION: a primeira sem dados (sem nome e InstanceID) e
  em seguida a completa. A sessão começa na completa;
* não existe "conexão fechada": o app pode sair e voltar com o cabo ligado. Uma nova
  IDENTIFICATION completa é uma nova sessão.

O acesso usa o usbfs do kernel (/dev/bus/usb), sem bibliotecas adicionais.
"""

from __future__ import annotations

import asyncio
import collections
import ctypes
import errno
import fcntl
import logging
import os
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Awaitable, Callable

from ..i18n import tr
from ..protocol import HEADER_SIZE, IDENT_PAYLOAD_SIZE, HeaderType, ProtocolError, parse_header

log = logging.getLogger(__name__)

# textos que o app exige (res/xml/accessory_filter.xml); a descrição precisa terminar
# com " (spacedesk)". A versão é "1.0": o XML do APK guarda o número 1.0 (o JADX mostra
# "1") e com outro texto o Android não abre o app nem concede a permissão sozinho
MANUFACTURER = "datronicsoft"
MODEL = "spacedesk"
VERSION = "1.0"
DESCRIPTION_SUFFIX = " (spacedesk)"

GOOGLE_VID = 0x18D1
APPLE_VID = 0x05AC
ACCESSORY_PIDS = (0x2D00, 0x2D01, 0x2D04, 0x2D05)   # 2d02/2d03 são só áudio

AOA_GET_PROTOCOL = 51
AOA_SEND_STRING = 52
AOA_START = 53

CHUNK = 16384                 # tamanho do buffer do driver do Android e limite do usbfs
READ_TIMEOUT_MS = 1000
WRITE_TIMEOUT_MS = 4000       # app fechado ou travado: ninguém lê os dados
POLL_INTERVAL = 1.0
SETTLE_S = 1.0                # o aparelho termina de se configurar antes do pedido
REAPPEAR_S = 12.0
MAX_ATTEMPTS = 3
MAX_PENDING = 1024 * 1024
MAX_CLIENT_PAYLOAD = 64 * 1024    # o app só envia mensagens pequenas


# ------------------------------------------------------------------------ usbfs

class _Ctrl(ctypes.Structure):
    _fields_ = [("request_type", ctypes.c_uint8), ("request", ctypes.c_uint8),
                ("value", ctypes.c_uint16), ("index", ctypes.c_uint16),
                ("length", ctypes.c_uint16), ("timeout", ctypes.c_uint32),
                ("data", ctypes.c_void_p)]


class _Bulk(ctypes.Structure):
    _fields_ = [("ep", ctypes.c_uint), ("length", ctypes.c_uint),
                ("timeout", ctypes.c_uint), ("data", ctypes.c_void_p)]


def _ioc(direction: int, nr: int, size: int) -> int:
    return (direction << 30) | (size << 16) | (ord("U") << 8) | nr


_CONTROL = _ioc(3, 0, ctypes.sizeof(_Ctrl))
_BULK = _ioc(3, 2, ctypes.sizeof(_Bulk))
_CLAIM = _ioc(2, 15, ctypes.sizeof(ctypes.c_uint))
_RELEASE = _ioc(2, 16, ctypes.sizeof(ctypes.c_uint))
_RESET = _ioc(0, 20, 0)
_CLEAR_HALT = _ioc(2, 21, ctypes.sizeof(ctypes.c_uint))


class UsbHandle:
    """Aparelho aberto pelo usbfs. Leitura e escrita podem ocorrer em threads diferentes."""

    def __init__(self, node: str):
        self.fd = os.open(node, os.O_RDWR | os.O_CLOEXEC)

    def control(self, request_type: int, request: int, value: int = 0, index: int = 0,
                data: bytes = b"", length: int = 0, timeout_ms: int = 1000) -> bytes:
        """Pedido de controle; com o bit 0x80 em ``request_type`` lê ``length`` bytes."""
        reading = bool(request_type & 0x80)
        size = length if reading else len(data)
        buf = ctypes.create_string_buffer(data if not reading else b"", max(1, size))
        arg = _Ctrl(request_type, request, value, index, size, timeout_ms, ctypes.addressof(buf))
        n = fcntl.ioctl(self.fd, _CONTROL, arg)
        return buf.raw[:n] if reading else b""

    def bulk_read(self, ep: int, length: int, timeout_ms: int) -> bytes:
        buf = ctypes.create_string_buffer(length)
        n = fcntl.ioctl(self.fd, _BULK, _Bulk(ep, length, timeout_ms, ctypes.addressof(buf)))
        return buf.raw[:n]

    def bulk_write(self, ep: int, data: bytes, timeout_ms: int) -> int:
        buf = ctypes.create_string_buffer(data, len(data))
        return fcntl.ioctl(self.fd, _BULK, _Bulk(ep, len(data), timeout_ms, ctypes.addressof(buf)))

    def claim(self, interface: int) -> None:
        fcntl.ioctl(self.fd, _CLAIM, ctypes.c_uint(interface))

    def release(self, interface: int) -> None:
        fcntl.ioctl(self.fd, _RELEASE, ctypes.c_uint(interface))

    def clear_halt(self, ep: int) -> None:
        fcntl.ioctl(self.fd, _CLEAR_HALT, ctypes.c_uint(ep))

    def reset(self) -> None:
        fcntl.ioctl(self.fd, _RESET)

    def close(self) -> None:
        fd, self.fd = self.fd, -1
        if fd >= 0:
            os.close(fd)


# ------------------------------------------------------------------------ sysfs

@dataclass
class UsbInterface:
    number: int
    cls: int
    sub: int
    proto: int
    label: str = ""
    bulk_in: int = 0
    bulk_out: int = 0


@dataclass
class UsbDevice:
    port: str                  # nome no sysfs, ex.: "1-4"
    bus: int
    dev: int
    vid: int
    pid: int
    product: str = ""
    interfaces: list[UsbInterface] = field(default_factory=list)

    @property
    def key(self) -> tuple[int, int]:
        return self.bus, self.dev

    @property
    def node(self) -> str:
        return f"/dev/bus/usb/{self.bus:03d}/{self.dev:03d}"

    @property
    def is_accessory(self) -> bool:
        return self.vid == GOOGLE_VID and self.pid in ACCESSORY_PIDS

    @property
    def is_android(self) -> bool:
        """Parece um Android que pode virar acessório? (MTP/PTP ou depuração USB)"""
        if self.is_accessory or self.vid == APPLE_VID:
            return False
        kinds = [(i.cls, i.sub, i.proto) for i in self.interfaces]
        if any(k == (0xE0, 1, 3) or k[0] == 2 and k[1] in (6, 13) for k in kinds):
            return False       # ancoragem USB ligada: já há rede IP pelo cabo
        return any(k == (6, 1, 1) or k == (0xFF, 0x42, 1) for k in kinds) or \
            any(i.label.upper() == "MTP" for i in self.interfaces)


def _read(path: Path, default: str = "") -> str:
    try:
        return path.read_text(errors="replace").strip()
    except OSError:
        return default


def scan_devices(root: str = "/sys/bus/usb/devices") -> list[UsbDevice]:
    """Aparelhos ligados, só pelo sysfs (não abre nem perturba nenhum deles)."""
    found = []
    try:
        entries = sorted(Path(root).iterdir())
    except OSError:
        return []
    for path in entries:
        if ":" in path.name or path.name.startswith("usb"):
            continue
        try:
            d = UsbDevice(path.name, int(_read(path / "busnum")), int(_read(path / "devnum")),
                          int(_read(path / "idVendor"), 16), int(_read(path / "idProduct"), 16),
                          _read(path / "product"))
            for ip in sorted(path.glob(f"{path.name}:*")):
                i = UsbInterface(int(_read(ip / "bInterfaceNumber"), 16),
                                 int(_read(ip / "bInterfaceClass"), 16),
                                 int(_read(ip / "bInterfaceSubClass"), 16),
                                 int(_read(ip / "bInterfaceProtocol"), 16),
                                 _read(ip / "interface"))
                for ep in ip.glob("ep_*"):
                    if _read(ep / "type") != "Bulk":
                        continue
                    addr = int(_read(ep / "bEndpointAddress"), 16)
                    if addr & 0x80:
                        i.bulk_in = addr
                    else:
                        i.bulk_out = addr
                d.interfaces.append(i)
        except ValueError:
            continue           # desconectado durante a leitura
        found.append(d)
    return found


def start_accessory(handle, server_name: str) -> int:
    """Pede ao Android que entre no modo acessório. Devolve a versão do AOA (0 = não tem)."""
    raw = handle.control(0xC0, AOA_GET_PROTOCOL, length=2)
    version = int.from_bytes(raw, "little") if len(raw) == 2 else 0
    if version < 1:
        return 0
    # limite do Android: 255 bytes por texto
    name = server_name.encode()[:200].decode(errors="ignore")
    texts = (MANUFACTURER, MODEL, name + DESCRIPTION_SUFFIX, VERSION, "", "extrascreen")
    for idx, text in enumerate(texts):
        if text:
            handle.control(0x40, AOA_SEND_STRING, index=idx, data=text.encode() + b"\0")
    handle.control(0x40, AOA_START)
    return version


# -------------------------------------------------------------------- transporte

class UsbWriter:
    """Lado de escrita de uma sessão, com a mesma interface do StreamWriter."""

    def __init__(self, link: "AccessoryLink", reader: asyncio.StreamReader):
        self._link = link
        self._reader = reader
        self._header: bytes | None = None
        self.closed = False
        self.broken = False
        self.dead = False          # marcado pela thread de escrita: descartar o resto da fila

    def write(self, data: bytes) -> None:
        if self.closed or self.broken or not data:
            return
        data = bytes(data)
        if self._header is not None:
            # cabeçalho e dados formam um grupo que nunca é separado na fila
            group, self._header = (self._header, data), None
        elif len(data) == HEADER_SIZE and parse_header(data).payload_length:
            self._header = data
            return
        else:
            group = (data,)
        self._link.enqueue(self, group)

    async def drain(self) -> None:
        while not self.broken and self._link.pending > MAX_PENDING:
            await asyncio.sleep(0.01)
        if self.broken:
            raise ConnectionResetError("o aparelho parou de ler pelo cabo USB")

    def close(self) -> None:
        """O que já está na fila (ex.: DISCONNECT) ainda é enviado."""
        if not self.closed:
            self.closed = True
            self._reader.feed_eof()

    def fail(self) -> None:
        if not self.broken:
            self.broken = True
            if not self.closed:
                self._reader.feed_eof()

    def get_extra_info(self, name: str, default=None):
        if name == "usb_port":
            return self._link.device.port
        return default


OnSession = Callable[[asyncio.StreamReader, UsbWriter], Awaitable[None]]


class AccessoryLink:
    """Um aparelho em modo acessório: duas threads de E/S e uma sessão por vez."""

    def __init__(self, device: UsbDevice, handle, loop: asyncio.AbstractEventLoop,
                 on_session: OnSession, on_change: Callable[[], None] = lambda: None):
        iface = next((i for i in device.interfaces if i.bulk_in and i.bulk_out
                      and (i.cls, i.sub, i.proto) == (0xFF, 0xFF, 0)), None)
        if iface is None:
            raise OSError(errno.ENODEV, "interface de acessório não encontrada")
        self.device = device
        self.iface = iface
        self.handle = handle
        self.loop = loop
        self.on_session = on_session
        self.on_change = on_change
        self.closed = threading.Event()
        self.pending = 0
        self.identified = False
        self._queue: collections.deque = collections.deque()
        self._cond = threading.Condition()
        self._sending = False
        self._buf = bytearray()
        self._reader: asyncio.StreamReader | None = None
        self._writer: UsbWriter | None = None
        self._task: asyncio.Task | None = None
        self._threads: list[threading.Thread] = []
        handle.claim(iface.number)

    @property
    def active(self) -> bool:
        return self._writer is not None and not (self._writer.closed or self._writer.broken)

    def start(self) -> None:
        for fn, name in ((self._read_loop, "usb-leitura"), (self._write_loop, "usb-escrita")):
            t = threading.Thread(target=fn, name=name, daemon=True)
            self._threads.append(t)
            t.start()

    # ---- threads
    def _call(self, fn, *args) -> None:
        try:
            self.loop.call_soon_threadsafe(fn, *args)
        except RuntimeError:       # laço já encerrado
            self.closed.set()

    def _read_loop(self) -> None:
        errors = 0
        while not self.closed.is_set():
            try:
                data = self.handle.bulk_read(self.iface.bulk_in, CHUNK, READ_TIMEOUT_MS)
            except OSError as e:
                if e.errno in (errno.ETIMEDOUT, errno.EINTR, errno.EAGAIN):
                    continue
                errors += 1
                if e.errno in (errno.ENODEV, errno.ESHUTDOWN, errno.EBADF) or errors > 5:
                    log.info("cabo USB desconectado (%s): %s", self.device.port, e.strerror)
                    break
                if e.errno == errno.EPIPE:
                    self._clear_halt(self.iface.bulk_in)
                self.closed.wait(0.1)
                continue
            errors = 0
            if data:
                self._call(self._on_data, data)
        self._shutdown()

    def _write_loop(self) -> None:
        while True:
            with self._cond:
                self._sending = False
                while not self._queue and not self.closed.is_set():
                    self._cond.wait(1.0)
                if self.closed.is_set():
                    return
                owner, group = self._queue.popleft()
                self._sending = True
            try:
                if not (owner.broken or owner.dead):
                    for part in group:
                        for off in range(0, len(part), CHUNK):
                            self.handle.bulk_write(self.iface.bulk_out, part[off:off + CHUNK],
                                                   WRITE_TIMEOUT_MS)
            except OSError as e:
                if e.errno == errno.EPIPE:
                    self._clear_halt(self.iface.bulk_out)
                if not self.closed.is_set():
                    log.info("envio pelo cabo USB interrompido (%s): %s", self.device.port,
                             e.strerror)
                owner.dead = True
                self._call(self._on_write_failed, owner)
            finally:
                size = sum(len(p) for p in group)
                with self._cond:
                    self.pending -= size

    def _clear_halt(self, ep: int) -> None:
        try:
            self.handle.clear_halt(ep)
        except OSError:
            pass

    def _shutdown(self) -> None:
        """Fim da thread de leitura: encerra a de escrita e libera o aparelho."""
        self.closed.set()
        with self._cond:
            self._cond.notify_all()
        self._threads[1].join(WRITE_TIMEOUT_MS / 1000 + 1)
        try:
            self.handle.release(self.iface.number)
        except OSError:
            pass
        self.handle.close()
        self._call(self._on_closed)

    # ---- laço asyncio
    def enqueue(self, owner: UsbWriter, group: tuple[bytes, ...]) -> None:
        with self._cond:
            self._queue.append((owner, group))
            self.pending += sum(len(p) for p in group)
            self._cond.notify_all()

    def _on_write_failed(self, owner: UsbWriter) -> None:
        owner.fail()
        self.on_change()

    def _on_closed(self) -> None:
        if self._writer:
            self._writer.fail()
        self.on_change()

    def _on_data(self, data: bytes) -> None:
        """Separa os pacotes do app e percebe quando ele começa uma sessão nova."""
        self._buf += data
        while len(self._buf) >= HEADER_SIZE:
            try:
                h = parse_header(bytes(self._buf[:HEADER_SIZE]))
                if h.payload_length > MAX_CLIENT_PAYLOAD:
                    raise ProtocolError(f"tamanho de dados inválido: {h.payload_length}")
            except ProtocolError as e:
                # cada mensagem do app começa numa transferência nova: basta descartar
                log.warning("dados inesperados pelo cabo USB descartados: %s", e)
                self._buf.clear()
                return
            size = HEADER_SIZE + h.payload_length
            if len(self._buf) < size:
                return
            packet = bytes(self._buf[:size])
            del self._buf[:size]
            if h.type == HeaderType.IDENTIFICATION:
                if h.payload_length >= IDENT_PAYLOAD_SIZE:
                    self._begin_session(packet)
                # a versão vazia que o app envia antes não traz nada a mais
                continue
            if self.active:
                self._reader.feed_data(packet)

    def _begin_session(self, ident: bytes) -> None:
        self.identified = True
        old, old_task = self._writer, self._task
        if old:
            with self._cond:       # nada da sessão anterior deve chegar ao app novo
                dropped = [it for it in self._queue if it[0] is old]
                self._queue = collections.deque(it for it in self._queue if it[0] is not old)
                self.pending -= sum(len(p) for _o, g in dropped for p in g)
            old.fail()
        reader = asyncio.StreamReader()
        reader.feed_data(ident)
        writer = UsbWriter(self, reader)
        self._reader, self._writer = reader, writer

        async def run():
            if old_task and not old_task.done():
                await asyncio.wait([old_task], timeout=10)   # devolve a tela antes
            try:
                await self.on_session(reader, writer)
            except Exception:  # noqa: BLE001
                log.exception("erro na sessão pelo cabo USB")
            finally:
                writer.close()
                self.on_change()
        self._task = self.loop.create_task(run())
        self.on_change()

    async def stop(self, reset: bool) -> None:
        """Encerra a ligação. ``reset`` pede ao Android que saia do modo acessório."""
        for _ in range(100):       # deixa sair o DISCONNECT
            with self._cond:
                idle = not self._queue and not self._sending
            if idle or self.closed.is_set():
                break
            await asyncio.sleep(0.01)
        if self._writer:
            self._writer.fail()
        if reset and not self.closed.is_set():
            try:
                await asyncio.to_thread(self.handle.reset)
            except OSError as e:
                log.debug("reset USB: %s", e)
        self.closed.set()
        with self._cond:
            self._cond.notify_all()
        for t in self._threads:
            await asyncio.to_thread(t.join, 6)
        if self._task and not self._task.done():
            await asyncio.wait([self._task], timeout=5)


# ----------------------------------------------------------------------- vigia

class UsbAccessoryHost:
    """Procura aparelhos Android no cabo e mantém uma ligação com cada um."""

    def __init__(self, server_name: str, on_session: OnSession,
                 notify: Callable[[str, object], None] | None = None,
                 scan: Callable[[], list[UsbDevice]] = scan_devices,
                 opener: Callable[[str], object] = UsbHandle):
        self.server_name = server_name
        self.on_session = on_session
        self._notify = notify
        self._scan = scan
        self._open = opener
        self.links: dict[tuple[int, int], AccessoryLink] = {}
        self._first_seen: dict[tuple[int, int], float] = {}
        self._handled: set[tuple[int, int]] = set()
        self._attempts: dict[str, int] = {}
        self._asked: dict[str, tuple[float, str]] = {}    # porta -> (quando, nome)
        self._last_present: dict[str, float] = {}
        self._problems: dict[str, str] = {}
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        self._task = asyncio.get_running_loop().create_task(self._run())
        log.info("procurando aparelhos Android no cabo USB")

    async def stop(self, reset: bool = True) -> None:
        if self._task:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
            self._task = None
        for link in list(self.links.values()):
            await link.stop(reset)
        self.links.clear()

    def status(self) -> list[dict]:
        """Situação de cada aparelho, para a interface."""
        out = []
        for link in self.links.values():
            if link.closed.is_set():
                continue
            out.append({"port": link.device.port, "name": link.device.product or "Android",
                        "state": "connected" if link.active else "ready"})
        for port, (_t, name) in self._asked.items():
            out.append({"port": port, "name": name, "state": "starting"})
        for port, text in self._problems.items():
            out.append({"port": port, "name": "Android", "state": "error", "detail": text})
        return out

    def _changed(self) -> None:
        if self._notify:
            self._notify("usb", self.status())

    def _problem(self, port: str, text: str) -> None:
        if self._problems.get(port) == text:
            return
        self._problems[port] = text
        log.warning("cabo USB (%s): %s", port, text)
        self._changed()

    async def _run(self) -> None:
        while True:
            try:
                await self._step(await asyncio.to_thread(self._scan))
            except Exception:  # noqa: BLE001
                log.exception("falha ao verificar os aparelhos USB")
            await asyncio.sleep(POLL_INTERVAL)

    async def _step(self, devices: list[UsbDevice]) -> None:
        now = time.monotonic()
        keys = {d.key for d in devices}
        for key in [k for k, link in self.links.items() if link.closed.is_set()]:
            del self.links[key]
            self._changed()
        for d in devices:
            self._last_present[d.port] = now
            self._first_seen.setdefault(d.key, now)
        self._handled &= keys
        self._first_seen = {k: t for k, t in self._first_seen.items() if k in keys}
        # cabo retirado de verdade (e não só a troca de modo): recomeça a contagem
        for port, t in list(self._last_present.items()):
            if now - t > 5:
                self._attempts.pop(port, None)
                del self._last_present[port]
                if self._problems.pop(port, None):
                    self._changed()
        for port, (t, name) in list(self._asked.items()):
            if now - t > REAPPEAR_S:
                del self._asked[port]
                self._problem(port, tr("{nome} não entrou no modo acessório. Desbloqueie a tela do "
                                       "aparelho, retire o cabo e ligue de novo.", nome=name))
        for d in devices:
            if d.key in self._handled or d.key in self.links:
                continue
            if d.is_accessory:
                self._open_link(d)
            elif d.is_android and now - self._first_seen[d.key] >= SETTLE_S:
                await self._ask(d)

    def _open_error(self, d: UsbDevice, e: OSError) -> None:
        if e.errno in (errno.EACCES, errno.EPERM):
            text = tr("sem permissão para usar o aparelho. Reinstale o ExtraScreen e religue o cabo.")
        elif e.errno == errno.EBUSY:
            text = tr("o aparelho está em uso por outro programa (outro ExtraScreen aberto?).")
        elif e.errno in (errno.ENODEV, errno.ENOENT):
            return             # retirado ou trocando de modo
        else:
            text = tr("não foi possível abrir o aparelho: {erro}", erro=e.strerror or e)
        self._problem(d.port, text)

    def _open_link(self, d: UsbDevice) -> None:
        if not any(i.bulk_in and i.bulk_out for i in d.interfaces):
            return             # ainda se configurando
        handle = None
        try:
            handle = self._open(d.node)
            link = AccessoryLink(d, handle, asyncio.get_running_loop(), self._session,
                                 self._changed)
        except OSError as e:
            # tenta de novo na próxima volta: o udev ajusta a permissão logo depois da conexão
            if handle is not None:
                handle.close()
            if time.monotonic() - self._first_seen[d.key] > 3:
                self._open_error(d, e)
            return
        self._asked.pop(d.port, None)
        self._problems.pop(d.port, None)
        self.links[d.key] = link
        link.start()
        log.info("aparelho pronto no cabo USB (%s): o app spacedesk abre a sessão sozinho", d.port)
        self._changed()

    async def _session(self, reader, writer: UsbWriter) -> None:
        self._attempts.pop(writer.get_extra_info("usb_port"), None)
        await self.on_session(reader, writer)

    async def _ask(self, d: UsbDevice) -> None:
        n = self._attempts.get(d.port, 0)
        if n >= MAX_ATTEMPTS:
            self._handled.add(d.key)
            self._problem(d.port, tr("o aparelho sai do modo acessório logo depois de entrar. Retire o "
                                     "cabo, abra o app spacedesk e ligue o cabo de novo."))
            return

        def ask() -> int:
            handle = self._open(d.node)
            try:
                return start_accessory(handle, self.server_name)
            finally:
                handle.close()
        try:
            version = await asyncio.to_thread(ask)
        except OSError as e:
            if e.errno in (errno.EACCES, errno.EPERM) and \
                    time.monotonic() - self._first_seen[d.key] < 4:
                return         # o udev ainda vai ajustar a permissão
            self._handled.add(d.key)
            if e.errno == errno.EPIPE:
                log.info("%s (%s) não aceita o modo acessório", d.product or "aparelho", d.port)
            else:
                self._open_error(d, e)
            return
        self._handled.add(d.key)
        if version < 1:
            log.info("%s (%s) não aceita o modo acessório", d.product or "aparelho", d.port)
            return
        self._attempts[d.port] = n + 1
        self._problems.pop(d.port, None)
        self._asked[d.port] = (time.monotonic(), d.product or "Android")
        log.info("%s (%s): modo acessório pedido (AOA %d)", d.product or "Android", d.port, version)
        self._changed()
