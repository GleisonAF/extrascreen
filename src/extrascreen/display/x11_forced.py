"""Monitor estendido em X11 usando um conector de vídeo livre da GPU.

Um conector desconectado (ex.: HDMI sem cabo) é forçado para "conectado" pelo
helper privilegiado; o X passa a enxergar uma nova saída, que recebe um modo
com a resolução do celular/tablet e é posicionada ao lado da tela principal.
O sistema operacional trata essa saída como um monitor real (Configurações >
Telas, arrastar janelas), e a imagem dela é capturada e transmitida.
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
import time
from pathlib import Path

from ..i18n import N_, tr
from . import helper
from .base import Backend, Display, DisplayError, session_type
from .xrandr import cvt_modeline, list_monitors, list_outputs, xrandr

log = logging.getLogger(__name__)
DRM = Path("/sys/class/drm")
_lock = asyncio.Lock()


def sysfs_to_xrandr(name: str) -> str | None:
    """card1-HDMI-A-2 -> HDMI-2; card1-DP-1 -> DP-1 (nomes do driver modesetting)."""
    m = re.match(r"^card\d+-(HDMI-A|DP|DVI-D|DVI-I|VGA)-(\d+)$", name)
    if not m:
        return None
    kind = {"HDMI-A": "HDMI", "DP": "DP", "DVI-D": "DVI-D", "DVI-I": "DVI-I", "VGA": "VGA"}[m.group(1)]
    return f"{kind}-{m.group(2)}"


def _primary_gpu_output(name: str) -> bool:
    """Saídas da GPU principal (modesetting) não têm sufixo de provedor (ex.: HDMI-1-0)."""
    return re.match(r"^(eDP|DP|HDMI|DVI-D|DVI-I|VGA)-\d+$", name) is not None


def _edid_len(p: Path) -> int:
    """Tamanho real do EDID (no sysfs, stat() sempre informa 0: é preciso ler)."""
    try:
        return len((p / "edid").read_bytes())
    except OSError:
        return 0


def physical_external() -> list[str]:
    """Monitores físicos externos (com EDID) ligados na GPU principal, fora o painel do
    notebook e as saídas forçadas pelo ExtraScreen.

    Medido em um Dell G3 3500 (monitor na USB-C/Thunderbolt = DP-1): ligar uma
    terceira saída na Intel força a reconfiguração das saídas ativas e o sinal
    DisplayPort que passa pelo Thunderbolt não volta — o monitor físico fica sem
    sinal. Por isso a tela virtual no X11 só é criada sem monitor externo na Intel."""
    ours = set(_active.values())
    found = []
    for p in sorted(DRM.glob("card*-*")):
        if p.name in ours or "-eDP-" in p.name or "-LVDS-" in p.name:
            continue
        xr = sysfs_to_xrandr(p.name)
        if not xr:
            continue
        try:
            status = (p / "status").read_text().strip()
        except OSError:
            continue
        if status == "connected" and _edid_len(p) > 0 and xr in {o.name for o in list_outputs()}:
            found.append(xr)
    return found


PHYSICAL_MSG = (N_("há um monitor físico ({mon}) ligado na mesma placa de vídeo; criar mais uma "
                "tela nela pode deixar esse monitor sem sinal. Para estender, ligue o monitor "
                "na porta HDMI do notebook (placa NVIDIA) ou use a sessão Wayland; enquanto "
                "isso, o aparelho espelha a tela"))


def free_crtcs() -> int | None:
    """Saídas internas (CRTCs) livres na GPU principal; None se não der para saber."""
    r = xrandr("--current", "--listproviders")
    m = re.search(r"crtcs:\s*(\d+).*name:modesetting", r.stdout)
    if not m:
        return None
    active = sum(1 for o in list_outputs() if o.active and _primary_gpu_output(o.name))
    return int(m.group(1)) - active


def ddi_port(sysfs_name: str) -> str | None:
    """Porta física (DDI) de um conector Intel: "B" para DP-1 ("AUX B/DDI B") e também
    para HDMI-A-1 ("i915 gmbus dpb"). Numa porta DisplayPort dual-mode o mesmo DDI
    aparece como dois conectores (DP e HDMI) que NÃO podem ser ligados juntos."""
    try:
        name = (Path(os.path.realpath(DRM / sysfs_name / "ddc")) / "name").read_text()
    except OSError:
        return None
    m = re.search(r"DDI ([A-Z])", name) or re.search(r"gmbus dp([a-z])\b", name)
    return m.group(1).upper() if m else None


def _port_busy(sysfs_name: str) -> str | None:
    """Outro conector da MESMA porta física está em uso (monitor ligado ou saída ativa)?"""
    port = ddi_port(sysfs_name)
    if not port:
        return None
    card = sysfs_name.split("-", 1)[0]
    for q in DRM.glob(f"{card}-*"):
        if q.name == sysfs_name or ddi_port(q.name) != port:
            continue
        try:
            status = (q / "status").read_text().strip()
            enabled = (q / "enabled").read_text().strip()
        except OSError:
            continue
        if enabled == "enabled" or (status == "connected" and _edid_len(q) > 0):
            return q.name
    return None


def free_connectors() -> list[tuple[str, str]]:
    """Pares (sysfs, xrandr) de conectores livres, HDMI primeiro (sem link training).
    Exclui conectores cuja porta física já está em uso por outro conector."""
    outputs = {o.name: o for o in list_outputs()}
    found = []
    for p in sorted(DRM.glob("card*-*")):
        xr = sysfs_to_xrandr(p.name)
        if not xr or xr not in outputs:
            continue
        busy = _port_busy(p.name)
        if busy:
            log.debug("%s ignorado: a porta física é a mesma de %s", p.name, busy)
            continue
        try:
            status = (p / "status").read_text().strip()
        except OSError:
            continue
        out = outputs[xr]
        forced_by_us = status == "connected" and out.connected and not out.active
        if status == "disconnected" or forced_by_us:
            found.append((p.name, xr))
    found.sort(key=lambda t: (0 if "HDMI" in t[0] else 1, t[0]))
    return found


class X11ForcedConnectorBackend(Backend):
    name = "x11-extend"
    kind = "extend"
    description = N_("Tela estendida (X11, conector de vídeo livre)")

    def __init__(self, position: str = "right"):
        self.position = position

    def probe(self) -> tuple[bool, str]:
        if session_type() != "x11" or not os.environ.get("DISPLAY"):
            return False, tr("requer uma sessão X11")
        if not free_connectors():
            return False, tr("nenhum conector de vídeo livre na GPU principal")
        phys = physical_external()
        if phys:
            return False, tr(PHYSICAL_MSG, mon=", ".join(phys))
        free = free_crtcs()
        if free is not None and free <= 0:
            return False, (tr("todas as saídas da placa de vídeo já estão em uso por monitores; "
                           "desligue um monitor ou use o modo Espelhar"))
        return helper.available()

    def _reference_monitor(self):
        mons = list_monitors()
        for m in mons:
            if m.primary:
                return m
        return mons[0] if mons else None

    async def create(self, width: int, height: int, label: str, fps: int) -> Display:
        async with _lock:
            return await asyncio.to_thread(self._create_sync, width, height, label, fps)

    def _create_sync(self, width: int, height: int, label: str, fps: int) -> Display:
        used = {d for d in _active}
        candidates = [c for c in free_connectors() if c[1] not in used]
        if not candidates:
            raise DisplayError(tr("não há conector de vídeo livre para criar outra tela"))
        phys = physical_external()
        if phys:
            raise DisplayError(tr(PHYSICAL_MSG, mon=", ".join(phys)))
        free = free_crtcs()
        if free is not None and free <= 0:
            raise DisplayError(tr("todas as saídas da placa de vídeo já estão em uso por monitores "
                               "(a Intel tem 3); desligue um monitor ou use o modo Espelhar"))
        sysfs, out = candidates[0]
        # posições atuais dos monitores: o GNOME rearranja tudo quando a saída nova
        # aparece, então elas são restauradas depois e a tela nova vai para a ponta
        layout = {m.name: (m.x, m.y) for m in list_monitors() if m.name != out}
        # o modo é cadastrado ANTES de ligar a saída: o GNOME reage ao "conectado" na
        # hora e, se a configuração guardada citar um modo que ainda não existe, cai numa
        # reconfiguração de emergência que pode deixar um monitor físico sem sinal
        self._prepare_mode(out, width, height)
        try:
            helper.run("on", sysfs)
        except helper.HelperError as e:
            raise DisplayError(tr("não foi possível ativar {saida}: {erro}", saida=sysfs, erro=e)) from e
        self._wait_connected(out)
        mode = self._apply_mode(out, width, height)
        geom = None
        for _attempt in range(3):
            r = xrandr(*self._layout_args(out, mode, layout, width, height))
            if r.returncode != 0:
                self._cleanup(sysfs, out, mode, layout)
                raise DisplayError(tr("xrandr recusou o modo {modo}: {erro}", modo=mode, erro=r.stderr.strip()))
            time.sleep(0.6)  # dá tempo ao GNOME de processar a mudança
            geom = self._wait_geometry(out)
            if geom and self._layout_ok(out, layout, geom):
                break
        if not geom:
            self._cleanup(sysfs, out, mode, layout)
            raise DisplayError(tr("a saída {saida} não ficou ativa", saida=out))
        x, y, w, h = geom
        _active[out] = sysfs
        _save_state(out, {"sysfs": sysfs, "mode": mode, "layout": layout, "pid": os.getpid()})
        log.info("tela estendida %s criada em %dx%d+%d+%d (conector %s, modo %s)",
                 out, w, h, x, y, sysfs, mode)
        source = (f"ximagesrc display-name={os.environ.get('DISPLAY', ':0')} "
                  f"startx={x} starty={y} endx={x + w - 1} endy={y + h - 1} "
                  f"use-damage=false show-pointer=true ! video/x-raw,framerate={fps}/1")
        return Display(name=out, x=x, y=y, width=w, height=h, source=source, kind="extend",
                       letterbox=True, backend=self,
                       extra={"fps": fps, "sysfs": sysfs, "mode": mode, "label": label,
                              "layout": layout, "want_size": (w, h)})

    def _layout_args(self, out: str, mode: str, layout: dict, width: int, height: int) -> list[str]:
        """Um único comando xrandr: restaura os monitores e posiciona a tela nova.

        "right" (padrão) = depois do monitor mais à direita; "left" = antes do mais à
        esquerda (desloca os demais); "above"/"below" = fora da área ocupada."""
        mons = {m.name: m for m in list_monitors()}
        sizes = {n: (mons[n].width, mons[n].height) for n in layout if n in mons}
        pos = dict(layout)
        if not pos:
            return ["--output", out, "--mode", mode]
        min_x = min(x for x, _ in pos.values())
        min_y = min(y for _, y in pos.values())
        max_x = max(pos[n][0] + sizes.get(n, (0, 0))[0] for n in pos)
        max_y = max(pos[n][1] + sizes.get(n, (0, 0))[1] for n in pos)
        if self.position == "left":
            pos = {n: (x + width, y) for n, (x, y) in pos.items()}
            new = (min_x, min_y)
        elif self.position == "above":
            pos = {n: (x, y + height) for n, (x, y) in pos.items()}
            new = (min_x, min_y)
        elif self.position == "below":
            new = (min_x, max_y)
        else:
            new = (max_x, min_y)
        args = []
        for n, (x, y) in pos.items():
            if n in mons:
                args += ["--output", n, "--pos", f"{x}x{y}"]
        args += ["--output", out, "--mode", mode, "--pos", f"{new[0]}x{new[1]}"]
        self._expected = {**pos, out: new}
        return args

    def _layout_ok(self, out: str, layout: dict, geom) -> bool:
        exp = getattr(self, "_expected", {})
        cur = {m.name: (m.x, m.y) for m in list_monitors()}
        return all(cur.get(n) == p for n, p in exp.items() if n in cur)

    def _wait_connected(self, out: str) -> None:
        import time
        for _ in range(30):
            for o in list_outputs():
                if o.name == out and o.connected:
                    return
            time.sleep(0.1)
        raise DisplayError(tr("o X não detectou a saída {saida} após ativá-la", saida=out))

    def _prepare_mode(self, out: str, width: int, height: int) -> str | None:
        try:
            name = f"TX_{width}x{height}_60"
            _, params = cvt_modeline(width, height, 60)
            xrandr("--newmode", name, *params)  # pode já existir
            r = xrandr("--addmode", out, name)
            return name if r.returncode == 0 or "already" in r.stderr.lower() else None
        except Exception as e:  # noqa: BLE001
            log.debug("não foi possível cadastrar o modo antes: %s", e)
            return None

    def _apply_mode(self, out: str, width: int, height: int) -> str:
        """Cria o modo; tenta 60 Hz e reduz a taxa se o pixel clock for alto demais."""
        last_err = ""
        for hz in (60, 50, 40, 30):
            name = f"TX_{width}x{height}_{hz}"
            _, params = cvt_modeline(width, height, hz)
            xrandr("--newmode", name, *params)  # pode já existir
            r = xrandr("--addmode", out, name)
            if r.returncode == 0 or "already" in r.stderr.lower():
                t = xrandr("--output", out, "--mode", name)
                if t.returncode == 0:
                    return name
                last_err = t.stderr.strip()
                xrandr("--delmode", out, name)
            else:
                last_err = r.stderr.strip()
        raise DisplayError(tr("nenhum modo {largura}x{altura} aceito em {saida}: {erro}",
                              largura=width, altura=height, saida=out, erro=last_err))

    def _wait_geometry(self, out: str):
        import time
        for _ in range(30):
            for m in list_monitors():
                if m.name == out:
                    return m.x, m.y, m.width, m.height
            time.sleep(0.1)
        return None

    def _cleanup(self, sysfs: str, out: str, mode: str | None, layout: dict | None = None) -> None:
        xrandr("--output", out, "--off")
        if layout:
            # devolve os monitores do usuário às posições de antes — só se continuarem
            # os mesmos; se um monitor foi ligado/desligado no meio, vale o arranjo atual
            current = {m.name for m in list_monitors() if m.name != out}
            if current == set(layout):
                args = []
                for n, (x, y) in layout.items():
                    args += ["--output", n, "--pos", f"{x}x{y}"]
                xrandr(*args)
            else:
                log.info("monitores mudaram durante a sessão; mantendo o arranjo atual")
        if mode:
            xrandr("--delmode", out, mode)
            xrandr("--rmmode", mode)
        try:
            helper.run("detect", sysfs)
        except helper.HelperError as e:
            log.warning("não foi possível devolver %s à detecção: %s", sysfs, e)

    async def release(self, display: Display) -> None:
        async with _lock:
            await asyncio.to_thread(self._cleanup, display.extra["sysfs"], display.name,
                                    display.extra.get("mode"), display.extra.get("layout"))
            _active.pop(display.name, None)
            _save_state(display.name, None)
            log.info("tela estendida %s removida", display.name)

    def enforce(self, display: Display):
        """Mantém a tela virtual como o aparelho precisa.

        O GNOME reconfigura todas as saídas quando um monitor físico é ligado ou
        desligado (ou nas Configurações): troca o modo da saída virtual pelo padrão
        de uma saída sem EDID (1024x768), a reposiciona — às vezes sobre outro
        monitor — ou a desliga. Aqui o modo é reaplicado e a tela volta para a
        ponta direita, sem sobreposição. Retorna a geometria nova se mudou algo.
        Só age se o problema persistir entre duas verificações (não briga com o
        GNOME no meio de uma reconfiguração)."""
        out = display.name
        # monitor físico ligado mas apagado por falta de saída livre: ele tem prioridade
        n = display.extra.get("checks", 0) + 1
        display.extra["checks"] = n
        if n % 2 == 0:
            phys = physical_external()
            if phys:
                return ("yield", phys[0])
        if n % 5 == 0:
            waiting = [o.name for o in list_outputs() if o.connected and not o.active
                       and o.name not in _active and _primary_gpu_output(o.name)]
            if waiting and (free_crtcs() or 0) <= 0:
                return ("yield", waiting[0])
        mons = list_monitors()
        ours = next((m for m in mons if m.name == out), None)
        others = [m for m in mons if m.name != out]
        heal_physical(mons, display.extra)
        want_w, want_h = display.extra.get("want_size", (display.width, display.height))
        problem = None
        if ours is None:
            problem = "desligada"
        elif (ours.width, ours.height) != (want_w, want_h):
            problem = tr("modo trocado para {modo}", modo=f"{ours.width}x{ours.height}")
        elif any(_overlap(ours, m) for m in others):
            problem = tr("sobreposta a outro monitor")
        if problem is None:
            display.extra.pop("problem", None)
            return None
        if display.extra.get("problem") != problem:
            display.extra["problem"] = problem  # espera a próxima verificação
            return None
        display.extra.pop("problem", None)
        mode = display.extra.get("mode")
        if not mode:
            return None
        log.warning("tela %s %s pelo sistema; restaurando %dx%d na ponta direita",
                    out, problem, want_w, want_h)
        x = max((m.x + m.width for m in others), default=0)
        y = min((m.y for m in others), default=0)
        r = xrandr("--output", out, "--mode", mode, "--pos", f"{x}x{y}")
        if r.returncode != 0:
            log.warning("não foi possível restaurar %s: %s", out, r.stderr.strip())
            return None
        time.sleep(0.4)
        return self.current_geometry(display)

    def current_geometry(self, display: Display):
        for m in list_monitors():
            if m.name == display.name:
                return m.x, m.y, m.width, m.height
        return None

    async def resize(self, display: Display, width: int, height: int) -> Display:
        async with _lock:
            def work():
                out = display.name
                old = display.extra.get("mode")
                mode = self._apply_mode(out, width, height)
                if old and old != mode:
                    xrandr("--delmode", out, old)
                    xrandr("--rmmode", old)
                x, y, w, h = self._wait_geometry(out)
                display.x, display.y, display.width, display.height = x, y, w, h
                display.extra["mode"] = mode
                display.source = re.sub(
                    r"startx=\d+ starty=\d+ endx=\d+ endy=\d+",
                    f"startx={x} starty={y} endx={x + w - 1} endy={y + h - 1}", display.source)
                return display
            return await asyncio.to_thread(work)


_active: dict[str, str] = {}


def _sysfs_name(xr_name: str) -> str | None:
    """DP-1 -> card?-DP-1, HDMI-1 -> card?-HDMI-A-1, eDP-1 -> card?-eDP-1 (GPU principal)."""
    m = re.match(r"^(eDP|DP|HDMI|DVI-D|DVI-I|VGA)-(\d+)$", xr_name)
    if not m:
        return None
    kind = {"HDMI": "HDMI-A"}.get(m.group(1), m.group(1))
    for p in DRM.glob(f"card*-{kind}-{m.group(2)}"):
        return p.name
    return None


def heal_physical(mons, state: dict) -> list[str]:
    """Religa monitores físicos que o kernel desativou enquanto o X os mostra ativos.

    Depois de uma reconfiguração desordenada, uma saída pode ficar "ligada" para o X
    (e para o GNOME, que passa a esperar por ela e deixa as outras telas pretas)
    mas desativada no kernel — o monitor fica sem sinal. Se isso persistir entre
    duas verificações, a saída é desligada e religada no mesmo modo e posição."""
    healed = []
    for m in mons:
        if m.name in _active:
            continue
        sysfs = _sysfs_name(m.name)
        if not sysfs:
            continue
        try:
            enabled = (DRM / sysfs / "enabled").read_text().strip()
            status = (DRM / sysfs / "status").read_text().strip()
        except OSError:
            continue
        key = f"dead:{m.name}"
        if status == "connected" and enabled == "disabled":
            if not state.get(key):
                state[key] = True  # confirma na próxima verificação
                continue
            state.pop(key, None)
            outs = {o.name: o for o in list_outputs()}
            mode = f"{m.width}x{m.height}"
            log.warning("monitor %s sem sinal (saída desativada no kernel); religando em %s+%d+%d",
                        m.name, mode, m.x, m.y)
            xrandr("--output", m.name, "--off")
            time.sleep(0.5)
            args = ["--output", m.name, "--mode", mode, "--pos", f"{m.x}x{m.y}"]
            if m.primary:
                args.append("--primary")
            r = xrandr(*args)
            if r.returncode != 0:
                xrandr("--output", m.name, "--auto")
            healed.append(m.name)
            _ = outs
        else:
            state.pop(key, None)
    return healed


def _overlap(a, b) -> bool:
    return a.x < b.x + b.width and b.x < a.x + a.width and \
        a.y < b.y + b.height and b.y < a.y + a.height


def _state_file() -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    return Path(base) / "extrascreen" / "x11-telas.json"


def _save_state(out: str, entry: dict | None) -> None:
    import json
    f = _state_file()
    try:
        data = json.loads(f.read_text()) if f.exists() else {}
    except (OSError, ValueError):
        data = {}
    if entry is None:
        data.pop(out, None)
    else:
        data[out] = entry
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(data))
    except OSError as e:
        log.warning("não foi possível gravar %s: %s", f, e)


def _owner_alive(entry: dict) -> bool:
    """A tela pertence a outro ExtraScreen que ainda está em execução?"""
    pid = entry.get("pid")
    if not isinstance(pid, int) or pid == os.getpid():
        return False
    try:
        cmdline = Path(f"/proc/{pid}/cmdline").read_bytes()
        return b"extrascreen" in cmdline or b"telaextra" in cmdline   # nome até a 0.2.0
    except OSError:
        return False


def cleanup_stale() -> list[str]:
    """Remove telas criadas por uma execução anterior que terminou sem limpar
    (queda, desligamento forçado). Restaura a posição dos monitores do usuário."""
    import json
    f = _state_file()
    try:
        data = json.loads(f.read_text()) if f.exists() else {}
    except (OSError, ValueError):
        data = {}
    cleaned = []
    for out, entry in list(data.items()):
        if out in _active:
            continue
        if _owner_alive(entry):
            log.info("tela %s em uso por outro ExtraScreen; mantida", out)
            continue
        sysfs = entry.get("sysfs", "")
        try:
            X11ForcedConnectorBackend()._cleanup(sysfs, out, entry.get("mode"), entry.get("layout"))
            cleaned.append(out)
            log.info("tela %s de uma execução anterior removida", out)
        except Exception as e:  # noqa: BLE001
            log.warning("não foi possível remover a tela antiga %s: %s", out, e)
        data.pop(out, None)
    try:
        if data:
            f.write_text(json.dumps(data))
        elif f.exists():
            f.unlink()
    except OSError:
        pass
    return cleaned
