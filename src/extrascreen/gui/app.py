"""Interface gráfica do ExtraScreen (GTK4 + libadwaita)."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from .. import APP_ID, __version__  # noqa: E402
from .. import profiles  # noqa: E402
from ..i18n import LANGUAGES, N_, set_language, tr  # noqa: E402
from .client import ServiceClient  # noqa: E402

MODES = [("auto", N_("Automático (estender se possível)")), ("extend", N_("Estender (tela adicional)")),
         ("mirror", N_("Espelhar (mesma imagem)"))]
POSITIONS = [("right", N_("À direita")), ("left", N_("À esquerda")), ("above", N_("Acima")), ("below", N_("Abaixo"))]
ENCODERS = [("auto", N_("Automático")), ("vaapi", N_("Placa de vídeo (VA-API)")), ("x264", N_("Processador (x264)"))]
RESOLUTIONS = [("auto", N_("Automática (a do aparelho)")), ("720p", "720p — HD"),
               ("1080p", "1080p — Full HD"), ("1440p", "1440p — QHD (2K)"), ("2160p", "2160p — 4K")]
APPROVALS = [("ask", N_("Perguntar a cada dispositivo novo")), ("auto", N_("Aceitar qualquer dispositivo da rede local")),
             ("allowlist", N_("Só dispositivos permitidos"))]
LANGUAGE_OPTIONS = [("auto", N_("Automático (idioma do sistema)")), *LANGUAGES.items()]
TOUCH_MODES = [("mouse", N_("Como mouse")), ("touch", N_("Toque nativo"))]
LINK_ICON = {"wifi": "network-wireless-symbolic", "usb": "extrascreen-usb-symbolic",
             "ethernet": "network-wired-symbolic", "local": "computer-symbolic"}
LINK_LABEL = {"wifi": "Wi-Fi", "usb": "USB", "ethernet": N_("Cabo de rede"), "local": N_("Este computador")}


def link_icon(link: str) -> Gtk.Image:
    img = Gtk.Image.new_from_icon_name(LINK_ICON.get(link, "network-workgroup-symbolic"))
    img.set_tooltip_text(tr(LINK_LABEL.get(link, N_("Rede"))))
    return img


def _register_icons() -> None:
    """Ícones próprios (ex.: USB). Instalado: hicolor; a partir do código: data/icons."""
    from pathlib import Path
    from gi.repository import Gdk
    display = Gdk.Display.get_default()
    if display is None:
        return
    theme = Gtk.IconTheme.get_for_display(display)
    dev = Path(__file__).resolve().parents[3] / "data" / "icons" / "symbolic"
    if dev.is_dir():
        theme.add_search_path(str(dev))


# uma entrada por linha: facilita traduzir e corrigir
HELP_LINES = [
    N_('<b>Como usar</b>'),
    N_('1. Instale o app <b>spacedesk</b> (Android ou iPhone/iPad) no aparelho.'),
    N_('2. Deixe o aparelho na mesma rede Wi-Fi do computador (ou ligue o Acesso Pessoal do iPhone pelo cabo USB).'),
    N_('   Android pelo <b>cabo USB</b>: basta ligar o cabo com a tela desbloqueada e aceitar o aviso para abrir o spacedesk. O app não tem botão para isso: a sessão começa sozinha. Enquanto “Conectar Android pelo cabo USB” (em Opções) estiver ligado, o aparelho não mostra os arquivos no computador.'),
    N_('3. Abra o app no aparelho (o servidor do computador liga sozinho quando o ExtraScreen abre): o computador aparece na lista. Se não aparecer, toque em “+” no app e digite um dos endereços mostrados na aba Início.'),
    N_('4. Na primeira conexão, aceite o aparelho no aviso que aparece no computador.'),
    "",
    N_('<b>Toque no aparelho</b>'),
    N_('O toque funciona como mouse e o cursor aparece onde o dedo encosta: tocar = clique; dois toques rápidos = clique duplo; encostar e arrastar = arrastar; segurar parado = clique direito; dois dedos = rolar. Em Opções → “Toque do aparelho” há também o toque nativo do GNOME (só no Wayland, sem cursor).'),
    "",
    N_('<b>Tela adicional x espelho</b>'),
    N_('• <b>Estender</b>: o aparelho vira um monitor a mais; arraste janelas para ele. No Ubuntu com Wayland (padrão) funciona sem configuração. No X11 é usada uma saída de vídeo livre da placa.'),
    N_('• <b>Espelhar</b>: o aparelho mostra a mesma imagem de um monitor do computador.'),
    "",
    N_('<b>Problemas comuns</b>'),
    N_('• <i>O computador não aparece no app</i>: confira se estão na mesma rede, se o firewall libera a porta 28252 (botão “Liberar no firewall” em Opções) e se a rede não isola os aparelhos (redes de visitantes costumam isolar).'),
    N_('• <i>Imagem travando ou atrasada</i>: em Opções escolha o perfil “Máxima fluidez” ou 30 quadros por segundo; no app do aparelho use 30 ou 60 quadros por segundo; prefira o cabo USB ou Wi-Fi de 5 GHz.'),
    "",
    N_('<b>Trocar do X11 para o Wayland</b>'),
    N_('No X11 a tela adicional ocupa uma saída de vídeo da placa; com um monitor físico ligado na mesma placa (por exemplo pela USB-C) isso pode deixar o monitor sem sinal, e o ExtraScreen passa a espelhar. No Wayland o próprio GNOME cria o monitor virtual por software, sem ocupar saída: funciona junto com monitores físicos em qualquer porta.'),
    N_('1. Salve seu trabalho e encerre a sessão: menu do canto superior direito → botão de desligar → <b>Encerrar sessão</b>.'),
    N_('2. Na tela de entrada, clique no seu nome. <b>Antes de digitar a senha</b>, clique na engrenagem no canto inferior direito.'),
    N_('3. Escolha <b>Ubuntu</b> (é o Wayland). “Ubuntu em Xorg” é o X11.'),
    N_('4. Digite a senha. O Ubuntu lembra essa escolha nas próximas vezes.'),
    N_('5. Para conferir: Configurações → Sistema → Sobre → <i>Sistema de janelas: Wayland</i>.'),
    N_('No Wayland, enquanto um aparelho estiver conectado, o GNOME pode mostrar um ícone de compartilhamento de tela na barra superior: é normal. Para desconectar, use o app do aparelho.'),
    N_('Para voltar ao X11, repita e escolha “Ubuntu em Xorg”. Se a engrenagem não aparecer, o Wayland está desativado neste computador (comum com placas NVIDIA antigas).'),
    "",
    N_('<b>Atualizar</b>'),
    N_('Use o botão “Instalar atualização…” no fim desta página e escolha o arquivo .deb novo (a Central de Aplicativos só instala, não atualiza).'),
    N_('• <i>Tela estendida indisponível no X11</i>: entre na sessão “Ubuntu” (Wayland) ou use Espelhar.'),
]

# respostas dos componentes com privilégio (helper/), traduzidas ao mostrar
HELPER_ERRORS = [N_("este arquivo não é um pacote do ExtraScreen"), N_("não foi possível ler o arquivo"),
                 N_("arquivo não encontrado"), N_("o arquivo precisa terminar em .deb"),
                 N_("precisa ser executado como root (pkexec)")]


def _idx(options, value) -> int:
    for i, (v, _label) in enumerate(options):
        if v == value:
            return i
    return 0


class MainWindow(Adw.ApplicationWindow):
    def __init__(self, app: "ExtraScreenApp"):
        super().__init__(application=app, title="ExtraScreen")
        self.app = app
        self.svc: ServiceClient = app.svc
        self.set_default_size(680, 760)
        self._loading = False
        self._cfg: dict = {}
        self._status: dict = {}
        self._pending_dialogs: dict[str, Adw.AlertDialog] = {}
        self._build_ui()
        self.svc.on_signal(self._on_signal)
        self._load_all()

    def _build_ui(self) -> None:
        self._client_rows: list = []
        self._addr_rows: list = []
        self._addr_key = None
        self._allowed_rows: list = []
        self.toasts = Adw.ToastOverlay()
        view = Adw.ToolbarView()
        header = Adw.HeaderBar()
        self.stack = Adw.ViewStack()
        switcher = Adw.ViewSwitcher(stack=self.stack, policy=Adw.ViewSwitcherPolicy.WIDE)
        header.set_title_widget(switcher)
        view.add_top_bar(header)
        self.banner = Adw.Banner()
        self.banner.set_button_label(tr("Ajuda"))
        self.banner.connect("button-clicked", lambda *_: self.stack.set_visible_child_name("help"))
        view.add_top_bar(self.banner)
        self.codec_banner = Adw.Banner(
            title=tr("Sem codec H.264: a imagem vai em JPEG, que usa mais rede."),
            button_label=tr("Instalar codecs"))
        self.codec_banner.connect("button-clicked", self._on_install_codecs)
        view.add_top_bar(self.codec_banner)
        view.set_content(self.stack)
        self.toasts.set_child(view)
        self.set_content(self.toasts)

        self.stack.add_titled_with_icon(self._build_home(), "home", tr("Início"), "video-display-symbolic")
        self.stack.add_titled_with_icon(self._build_settings(), "settings", tr("Opções"),
                                        "emblem-system-symbolic")
        self.stack.add_titled_with_icon(self._build_help(), "help", tr("Ajuda"), "help-about-symbolic")

    def _load_all(self) -> None:
        self.refresh_config()
        self.refresh_status()
        self._load_log()

    def _on_language_changed(self, *_args) -> None:
        if self._loading:
            return
        code = LANGUAGE_OPTIONS[self.lang_row.get_selected()][0]

        def rebuild() -> bool:
            page = self.stack.get_visible_child_name()
            set_language(code)
            self._build_ui()
            self._load_all()
            self.stack.set_visible_child_name(page)
            return False

        def done(_result, err) -> None:
            if err:
                self._toast(err)
            else:
                GLib.idle_add(rebuild)   # fora do sinal da linha que será destruída
        self.svc.set_config({"language": code}, done)

    # ------------------------------------------------------------------- início
    def _build_home(self) -> Gtk.Widget:
        page = Adw.PreferencesPage()
        top = Adw.PreferencesGroup()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                      halign=Gtk.Align.CENTER, margin_top=12, margin_bottom=6)
        self.state_icon = Gtk.Image.new_from_icon_name("video-display-symbolic")
        self.state_icon.set_pixel_size(64)
        self.state_title = Gtk.Label(css_classes=["title-1"])
        self.state_sub = Gtk.Label(css_classes=["dim-label"], wrap=True, justify=Gtk.Justification.CENTER)
        self.toggle_btn = Gtk.Button(css_classes=["pill", "suggested-action"], halign=Gtk.Align.CENTER)
        self.toggle_btn.connect("clicked", self._on_toggle)
        for w in (self.state_icon, self.state_title, self.state_sub, self.toggle_btn):
            box.append(w)
        top.add(box)
        page.add(top)

        self.addr_group = Adw.PreferencesGroup(
            title=tr("Como conectar"),
            description=tr("No app spacedesk, escolha este computador na lista ou adicione um destes endereços."))
        page.add(self.addr_group)
        self.clients_group = Adw.PreferencesGroup(title=tr("Dispositivos conectados"))
        self.no_clients = Adw.ActionRow(title=tr("Nenhum dispositivo conectado"))
        self.no_clients.add_css_class("dim-label")
        self.clients_group.add(self.no_clients)
        page.add(self.clients_group)
        return page

    # ----------------------------------------------------------- configurações
    def _combo(self, title, options, subtitle="") -> Adw.ComboRow:
        row = Adw.ComboRow(title=title, subtitle=subtitle)
        row.set_model(Gtk.StringList.new([tr(label) for _v, label in options]))
        row.connect("notify::selected", self._on_setting_changed)
        return row

    def _spin(self, title, lo, hi, step, subtitle="") -> Adw.SpinRow:
        row = Adw.SpinRow.new_with_range(lo, hi, step)
        row.set_title(title)
        row.set_subtitle(subtitle)
        row.connect("notify::value", self._on_setting_changed)
        return row

    def _switch(self, title, subtitle="") -> Adw.SwitchRow:
        row = Adw.SwitchRow(title=title, subtitle=subtitle)
        row.connect("notify::active", self._on_setting_changed)
        return row

    def _build_profile_table(self) -> Adw.PreferencesGroup:
        """Tabela de perfis: escolher uma linha aplica resolução, quadros/s e qualidade."""
        g = Adw.PreferencesGroup(
            title=tr("Perfil de imagem"),
            description=tr("Compare e escolha. As notas vêm de medições com o app do iPhone pelo "
                        "cabo USB; variam com o aparelho, a rede e o conteúdo da tela."))
        grid = Gtk.Grid(column_spacing=14, row_spacing=4, margin_top=10, margin_bottom=10,
                        margin_start=12, margin_end=12)
        heads = ["", tr("Perfil"), tr("Resolução"), tr("Quadros/s"), tr("Imagem"), tr("Fluidez"), tr("Rede")]
        for col, text in enumerate(heads):
            lbl = Gtk.Label(label=text, xalign=0, css_classes=["caption-heading", "dim-label"])
            grid.attach(lbl, col, 0, 1, 1)
        self._profile_checks: dict[str, Gtk.CheckButton] = {}
        group_btn = None
        res_label = {"auto": tr("do aparelho"), "720p": "720p HD", "1080p": "1080p Full HD",
                     "1440p": "1440p QHD", "2160p": "2160p 4K"}
        for row, p in enumerate(profiles.PROFILES, start=1):
            chk = Gtk.CheckButton(valign=Gtk.Align.CENTER)
            if group_btn is None:
                group_btn = chk
            else:
                chk.set_group(group_btn)
            chk.connect("toggled", self._on_profile_toggled, p.id)
            self._profile_checks[p.id] = chk
            name = Gtk.Label(xalign=0, use_markup=True, wrap=True, max_width_chars=26)
            name.set_markup(f"<b>{GLib.markup_escape_text(tr(p.name))}</b>\n"
                            f"<small>{GLib.markup_escape_text(tr(p.hint))}</small>")
            cells = [chk, name,
                     Gtk.Label(label=res_label.get(p.resolution, p.resolution), xalign=0),
                     Gtk.Label(label=tr("até {n}", n=p.fps), xalign=0),
                     self._dots(p.image), self._dots(p.fluidity),
                     Gtk.Label(label=tr(p.network), xalign=0)]
            for col, w in enumerate(cells):
                if col == 1:
                    click = Gtk.GestureClick()
                    click.connect("released", lambda *_a, c=chk: c.set_active(True))
                    w.add_controller(click)
                grid.attach(w, col, row, 1, 1)
        # escolha "personalizado" (oculta): fica ativa quando o ajuste manual não bate com um perfil
        self._custom_check = Gtk.CheckButton(visible=False)
        self._custom_check.set_group(group_btn)
        frame = Gtk.Frame(child=grid)
        frame.add_css_class("view")
        g.add(frame)
        self._custom_label = Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label"],
                                       margin_top=6, visible=False,
                                       label=tr("Personalizado: os valores do ajuste manual abaixo "
                                             "não correspondem a nenhum perfil."))
        g.add(self._custom_label)
        return g

    @staticmethod
    def _dots(n: int) -> Gtk.Label:
        lbl = Gtk.Label(xalign=0, use_markup=True, tooltip_text=tr("{n} de 5", n=n))
        lbl.set_markup("●" * n + f'<span alpha="30%">{"●" * (5 - n)}</span>')
        return lbl

    def _select_profile_widget(self, pid: str) -> None:
        chk = self._profile_checks.get(pid)
        (chk or self._custom_check).set_active(True)
        self._custom_label.set_visible(chk is None)

    def _on_profile_toggled(self, chk: Gtk.CheckButton, pid: str) -> None:
        if self._loading or not chk.get_active():
            return
        values = profiles.settings_for(pid)
        self._loading = True
        try:
            self.res_row.set_selected(_idx(RESOLUTIONS, values["resolution"]))
            self.fps_row.set_value(values["fps"])
            self.quality_row.set_value(values["quality"])
        finally:
            self._loading = False
        self._custom_label.set_visible(False)
        self._on_setting_changed()
        self._toast(tr("Perfil “{nome}” aplicado", nome=tr(profiles.BY_ID[pid].name)))

    def _build_settings(self) -> Gtk.Widget:
        page = Adw.PreferencesPage()
        g = Adw.PreferencesGroup()
        self.lang_row = Adw.ComboRow(title=tr("Idioma"), subtitle="Language · Idioma · 语言")
        self.lang_row.set_model(Gtk.StringList.new([tr(label) for _v, label in LANGUAGE_OPTIONS]))
        self.lang_row.connect("notify::selected", self._on_language_changed)
        g.add(self.lang_row)
        page.add(g)
        page.add(self._build_profile_table())
        g = Adw.PreferencesGroup(title=tr("Tela"))
        self.mode_row = self._combo(tr("Modo"), MODES)
        self.pos_row = self._combo(tr("Posição da tela adicional"), POSITIONS)
        self.mon_row = Adw.ComboRow(title=tr("Monitor espelhado"))
        self.mon_row.connect("notify::selected", self._on_setting_changed)
        self._monitors: list[str] = [""]
        for r in (self.mode_row, self.pos_row, self.mon_row):
            g.add(r)
        page.add(g)

        g = Adw.PreferencesGroup(title=tr("Ajuste manual da imagem"),
                                 description=tr("Mudar estes valores troca o perfil para “Personalizado”."))
        self.res_row = self._combo(tr("Resolução"), RESOLUTIONS,
                                   tr("Mantém o formato da tela do aparelho. Acima da resolução dele: "
                                   "mais área de trabalho e mais uso de rede"))
        self.fps_row = self._spin(tr("Quadros por segundo"), 5, 120, 5,
                                  tr("O servidor mantém este ritmo; o app do aparelho também tem um "
                                  "limite (use o menor dos dois)"))
        self.quality_row = self._spin(tr("Qualidade"), 10, 100, 5)
        self.enc_row = self._combo(tr("Codificador de vídeo"), ENCODERS)
        self.bitrate_row = self._spin(tr("Taxa de bits (kbit/s)"), 500, 50000, 500,
                                      tr("Usada pelo codificador do processador"))
        for r in (self.res_row, self.fps_row, self.quality_row, self.enc_row, self.bitrate_row):
            g.add(r)
        page.add(g)

        g = Adw.PreferencesGroup(title=tr("Conexão e segurança"))
        self.approval_row = self._combo(tr("Novos dispositivos"), APPROVALS)
        self.input_row = self._switch(tr("Usar toque e teclado do aparelho"))
        self.touch_row = self._combo(
            tr("Toque do aparelho"), TOUCH_MODES,
            tr("Como mouse mostra o cursor (gestos na Ajuda); nativo só no Wayland"))
        self.usb_row = self._switch(
            tr("Conectar Android pelo cabo USB"),
            tr("O aparelho ligado no cabo vira tela em vez de mostrar os arquivos. Desligue para "
            "copiar arquivos ou usar o adb"))
        self.login_row = self._switch(tr("Ligar o servidor ao entrar na sessão"))
        self.public_row = self._switch(tr("Aceitar endereços fora da rede local"),
                                       tr("Não recomendado: expõe o computador"))
        self.name_row = Adw.EntryRow(title=tr("Nome mostrado no aparelho"), show_apply_button=True)
        self.name_row.connect("apply", self._on_setting_changed)
        self.port_row = self._spin(tr("Porta"), 1024, 65535, 1, tr("O app spacedesk usa 28252"))
        fw = Adw.ActionRow(title="Firewall", subtitle=tr("Libera a porta só para a rede local (ufw)"))
        fw_btn = Gtk.Button(label=tr("Liberar no firewall"), valign=Gtk.Align.CENTER)
        fw_btn.connect("clicked", self._on_firewall)
        fw.add_suffix(fw_btn)
        for r in (self.approval_row, self.input_row, self.touch_row, self.usb_row, self.login_row,
                  self.name_row,
                  self.port_row, self.public_row, fw):
            g.add(r)
        page.add(g)

        self.allowed_group = Adw.PreferencesGroup(title=tr("Dispositivos permitidos"))
        page.add(self.allowed_group)
        return page

    # -------------------------------------------------------------------- ajuda
    def _build_help(self) -> Gtk.Widget:
        page = Adw.PreferencesPage()
        g = Adw.PreferencesGroup()
        lbl = Gtk.Label(use_markup=True, wrap=True, xalign=0, margin_top=6, margin_bottom=6)
        lbl.set_markup("\n".join(tr(line) if line else "" for line in HELP_LINES))
        g.add(lbl)
        page.add(g)
        self.backends_group = Adw.PreferencesGroup(title=tr("Diagnóstico desta sessão"))
        page.add(self.backends_group)
        self._backend_rows: list = []
        lg = Adw.PreferencesGroup(title=tr("Mensagens recentes"))
        self.log_view = Gtk.TextView(editable=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR,
                                     cursor_visible=False, top_margin=8, bottom_margin=8,
                                     left_margin=8, right_margin=8)
        sw = Gtk.ScrolledWindow(min_content_height=220, child=self.log_view)
        sw.add_css_class("card")
        self.log_scroll = sw
        lg.add(sw)
        page.add(lg)
        page.add(self._build_update_group())
        about = Adw.PreferencesGroup(
            description=f"ExtraScreen {__version__} — " + tr(
                "servidor Linux compatível com os apps spacedesk. "
                "Projeto independente, sem vínculo com a datronicsoft."))
        page.add(about)
        return page

    # -------------------------------------------------------------- atualização
    def _build_update_group(self) -> Adw.PreferencesGroup:
        g = Adw.PreferencesGroup(
            title=tr("Atualização"),
            description=tr("A Central de Aplicativos só instala pacotes .deb; para atualizar, "
                        "escolha aqui o arquivo da versão nova."))
        row = Adw.ActionRow(title=tr("Versão instalada: {versao}", versao=__version__),
                            subtitle=tr("Arquivo extrascreen_VERSÃO_all.deb"))
        self.update_btn = Gtk.Button(label=tr("Instalar atualização…"), valign=Gtk.Align.CENTER,
                                     css_classes=["suggested-action"])
        self.update_btn.connect("clicked", self._on_update_clicked)
        row.add_suffix(self.update_btn)
        g.add(row)
        return g

    def _on_update_clicked(self, _btn) -> None:
        from pathlib import Path
        dlg = Gtk.FileDialog(title=tr("Escolha o pacote do ExtraScreen"), modal=True)
        flt = Gtk.FileFilter()
        flt.set_name(tr("Pacote do ExtraScreen (.deb)"))
        flt.add_pattern("extrascreen*.deb")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(flt)
        dlg.set_filters(filters)
        dlg.set_default_filter(flt)
        downloads = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD)
        for folder in (Path(downloads or Path.home()), Path.home()):
            if folder.is_dir():
                dlg.set_initial_folder(Gio.File.new_for_path(str(folder)))
                break
        dlg.open(self, None, self._on_update_file)

    def _on_update_file(self, dlg, res) -> None:
        from pathlib import Path
        try:
            chosen = dlg.open_finish(res)
        except GLib.Error:
            return  # cancelado
        path = chosen.get_path() if chosen else None
        if not path:
            return
        installed = Path("/usr/libexec/extrascreen/install-update")
        helper = installed if installed.exists() else \
            Path(__file__).resolve().parents[3] / "helper" / "install-update"
        self.update_btn.set_sensitive(False)
        self.update_btn.set_label(tr("Instalando…"))
        try:
            proc = Gio.Subprocess.new(["pkexec", str(helper), path],
                                      Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_MERGE)
        except GLib.Error as e:
            self._update_done({"ok": False, "error": e.message})
            return

        def finished(p, r):
            try:
                _ok, out, _err = p.communicate_utf8_finish(r)
            except GLib.Error as e:
                self._update_done({"ok": False, "error": e.message})
                return
            if p.get_exit_status() == 126:
                self._update_done({"ok": False, "error": tr("instalação cancelada")})
                return
            try:
                data = json.loads((out or "").strip().splitlines()[-1])
            except (ValueError, IndexError):
                data = {"ok": False, "error": (out or tr("falha desconhecida")).strip()[-200:]}
            self._update_done(data)
        proc.communicate_utf8_async(None, None, finished)

    def _update_done(self, data: dict) -> None:
        self.update_btn.set_sensitive(True)
        self.update_btn.set_label(tr("Instalar atualização…"))
        if not data.get("ok"):
            self._toast(tr("Atualização não instalada: {erro}", erro=tr(data.get("error", ""))))
            return
        self._toast(tr("Atualizado para a versão {versao}. Reiniciando…",
                       versao=data.get("version", "")))

        def restart():
            # o serviço antigo sai; a versão nova é iniciada ao reabrir a janela
            try:
                self.svc.call("Quit", timeout=5000)
            except GLib.Error:
                pass
            import os
            exe = "/usr/bin/extrascreen"
            if os.path.exists(exe):
                os.execv(sys.executable, [sys.executable, exe])
            os.execv(sys.executable, [sys.executable, "-m", "extrascreen.gui.app"])
        GLib.timeout_add(1500, lambda: restart() or False)

    def refresh_config(self) -> None:
        try:
            self._cfg = self.svc.config()
        except GLib.Error as e:
            self._toast(tr("Serviço indisponível: {erro}", erro=e.message))
            return
        c = self._cfg
        self._loading = True
        try:
            self.lang_row.set_selected(_idx(LANGUAGE_OPTIONS, c.get("language", "auto")))
            self.mode_row.set_selected(_idx(MODES, c["mode"]))
            self.pos_row.set_selected(_idx(POSITIONS, c["position"]))
            self.res_row.set_selected(_idx(RESOLUTIONS, c.get("resolution", "auto")))
            self.fps_row.set_value(c["fps"])
            self.quality_row.set_value(c["quality"])
            self.enc_row.set_selected(_idx(ENCODERS, c["encoder"]))
            self.bitrate_row.set_value(c["bitrate_kbps"])
            self.approval_row.set_selected(_idx(APPROVALS, c["approval"]))
            self.input_row.set_active(c["input_enabled"])
            self.touch_row.set_selected(_idx(TOUCH_MODES, c.get("touch_mode", "mouse")))
            self.login_row.set_active(c["start_on_login"])
            self.usb_row.set_active(c.get("usb_android", True))
            self.public_row.set_active(c["allow_public"])
            self.name_row.set_text(c["server_name"])
            self.port_row.set_value(c["port"])
            self._load_monitors(c["monitor"])
            self._fill_allowed(c.get("allowed_devices", {}))
            self._select_profile_widget(profiles.matching_profile(c))
        finally:
            self._loading = False
        self._update_sensitivity()

    def _load_monitors(self, current: str) -> None:
        try:
            mons = json.loads(self.svc.call("ListMonitors")[0])
        except GLib.Error:
            mons = []
        self._monitors = [""] + [m["name"] for m in mons]
        labels = [tr("Principal")] + [f"{m['name']} ({m['width']}×{m['height']})" for m in mons]
        self.mon_row.set_model(Gtk.StringList.new(labels))
        self.mon_row.set_selected(self._monitors.index(current) if current in self._monitors else 0)

    def _fill_allowed(self, allowed: dict) -> None:
        for r in self._allowed_rows:
            self.allowed_group.remove(r)
        self._allowed_rows = []
        if not allowed:
            r = Adw.ActionRow(title=tr("Nenhum dispositivo salvo"))
            r.add_css_class("dim-label")
            self.allowed_group.add(r)
            self._allowed_rows.append(r)
            return
        for iid, name in allowed.items():
            r = Adw.ActionRow(title=GLib.markup_escape_text(name or tr("Dispositivo")),
                              subtitle=GLib.markup_escape_text(iid))
            b = Gtk.Button(icon_name="user-trash-symbolic", valign=Gtk.Align.CENTER,
                           tooltip_text=tr("Esquecer"), css_classes=["flat"])
            b.connect("clicked", lambda _b, i=iid: self._forget(i))
            r.add_suffix(b)
            self.allowed_group.add(r)
            self._allowed_rows.append(r)

    def _forget(self, iid: str) -> None:
        self.svc.call_async("ForgetDevice", "s", (iid,), lambda *_: self.refresh_config())

    def _update_sensitivity(self) -> None:
        mode = MODES[self.mode_row.get_selected()][0]
        self.pos_row.set_sensitive(mode != "mirror")
        self.mon_row.set_sensitive(mode != "extend")
        self.touch_row.set_sensitive(self.input_row.get_active())

    def refresh_status(self, status: dict | None = None) -> None:
        if status is None:
            try:
                status = self.svc.status()
            except GLib.Error as e:
                self._toast(tr("Serviço indisponível: {erro}", erro=e.message))
                return
        self._status = status
        running = status["running"]
        b = status.get("backend", {})
        if running:
            self.state_icon.set_from_icon_name("video-joined-displays-symbolic")
            self.state_title.set_label(tr("Servidor ligado"))
            kind = tr("tela adicional") if b.get("kind") == "extend" else tr("espelho")
            self.state_sub.set_label(tr("Aguardando aparelhos como “{nome}” — modo: {modo}",
                                        nome=status["name"], modo=kind))
            self.toggle_btn.set_label(tr("Desligar"))
            self.toggle_btn.remove_css_class("suggested-action")
            self.toggle_btn.add_css_class("destructive-action")
        else:
            self.state_icon.set_from_icon_name("video-display-symbolic")
            self.state_title.set_label(tr("Servidor desligado"))
            self.state_sub.set_label(tr("Ligue para usar um celular ou tablet como tela."))
            self.toggle_btn.set_label(tr("Ligar"))
            self.toggle_btn.remove_css_class("destructive-action")
            self.toggle_btn.add_css_class("suggested-action")
        err = status.get("error") or b.get("error", "")
        if err:
            self.banner.set_use_markup(False)  # texto puro: sem "&apos;" e afins
            self.banner.set_title(status.get("hint") or err)
            self.banner.set_revealed(True)
        else:
            self.banner.set_revealed(False)
        codecs = status.get("codecs") or {}
        self.codec_banner.set_revealed(bool(codecs) and not codecs.get("h264"))
        self._fill_addresses(status)
        self._fill_clients(status.get("clients", []))

    def _fill_addresses(self, st: dict) -> None:
        key = (tuple((a["address"], a.get("link")) for a in st.get("addresses", [])),
               json.dumps(st.get("usb")), st.get("running"),
               st.get("port"), st.get("session_type"), (st.get("backend") or {}).get("description"))
        if key == getattr(self, "_addr_key", None):
            return
        self._addr_key = key
        for r in self._addr_rows:
            self.addr_group.remove(r)
        self._addr_rows = []
        addrs = st.get("addresses", [])
        if not addrs:
            r = Adw.ActionRow(title=tr("Sem rede"), subtitle=tr("Conecte o computador a uma rede Wi-Fi ou cabo"))
            self.addr_group.add(r)
            self._addr_rows.append(r)
        for a in addrs:
            r = Adw.ActionRow(title=a["address"], subtitle=a["kind"])
            r.set_subtitle_selectable(True)
            r.add_prefix(link_icon(a.get("link", "")))
            copy = Gtk.Button(icon_name="edit-copy-symbolic", valign=Gtk.Align.CENTER,
                              css_classes=["flat"], tooltip_text=tr("Copiar"))
            copy.connect("clicked", lambda _b, t=a["address"]: self._copy(t))
            r.add_suffix(copy)
            self.addr_group.add(r)
            self._addr_rows.append(r)
        usb = st.get("usb") or {}
        if usb.get("enabled"):
            title, sub = self._usb_text(usb.get("devices") or [])
            r = Adw.ActionRow(title=title, subtitle=GLib.markup_escape_text(sub))
            r.add_prefix(link_icon("usb"))
            self.addr_group.add(r)
            self._addr_rows.append(r)
        info = Adw.ActionRow(title=tr("Porta {porta}", porta=st.get("port", 28252)),
                             subtitle=tr("Sessão {tipo} — {tela}", tipo=st.get("session_type", "?"),
                                         tela=(st.get("backend") or {}).get("description")
                                         or tr("sem backend")))
        self.addr_group.add(info)
        self._addr_rows.append(info)

    @staticmethod
    def _usb_text(devices: list) -> tuple[str, str]:
        """Texto da linha do cabo USB (Android) na aba Início."""
        title = tr("Cabo USB (Android)")
        by_state = {d["state"]: d for d in devices}
        if "connected" in by_state:
            return title, tr("Conectado pelo cabo")
        if "ready" in by_state:
            return title, (tr("Aparelho pronto: abra o app spacedesk nele. Se a tela ficar preta depois de "
                           "permitir o acesso USB, feche o app e abra de novo"))
        if "starting" in by_state:
            return title, tr("Preparando o aparelho… aceite o aviso para abrir o spacedesk")
        if "error" in by_state:
            return title, by_state["error"].get("detail", tr("Falha no cabo USB"))
        return title, (tr("Ligue o aparelho pelo cabo com a tela desbloqueada: o app spacedesk "
                       "abre a sessão sozinho, sem botão"))

    @staticmethod
    def _client_subtitle(c: dict) -> str:
        s = c.get("stats") or {}
        parts = [tr(LINK_LABEL.get(c.get("link", ""), "")), c.get("os", ""),
                 f"{c['width']}×{c['height']}", tr(c.get("state", ""))]
        if s.get("send_fps"):
            parts.append(tr("{atual:.0f}/{alvo} qps", atual=s["send_fps"], alvo=s.get("target_fps", 0)))
        if s.get("send_kbps"):
            parts.append(f"{s['send_kbps'] / 1000:.1f} Mbit/s")
        if s.get("rtt_ms") is not None:
            parts.append(f"{s['rtt_ms']:.0f} ms")
        return GLib.markup_escape_text(" · ".join(p for p in parts if p))

    def _fill_clients(self, clients: list) -> None:
        """Atualiza só o texto das linhas existentes; recria apenas se a lista mudou
        (recriar widgets a cada 2 s força redesenho da janela inteira)."""
        ids = [c["session_id"] for c in clients]
        if ids == [sid for sid, _ in self._client_rows]:
            for (_sid, row), c in zip(self._client_rows, clients):
                sub = self._client_subtitle(c)
                if row.get_subtitle() != sub:
                    row.set_subtitle(sub)
            return
        for _sid, r in self._client_rows:
            self.clients_group.remove(r)
        self._client_rows = []
        self.no_clients.set_visible(not clients)
        for c in clients:
            r = Adw.ActionRow(title=GLib.markup_escape_text(c.get("device_name") or c["peer"]),
                              subtitle=self._client_subtitle(c))
            r.add_prefix(link_icon(c.get("link", "")))
            b = Gtk.Button(label=tr("Desconectar"), valign=Gtk.Align.CENTER, css_classes=["flat"])
            b.connect("clicked", lambda _b, sid=c["session_id"]: self.svc.call_async(
                "DisconnectClient", "u", (sid,)))
            r.add_suffix(b)
            self.clients_group.add(r)
            self._client_rows.append((c["session_id"], r))

    def _fill_backends(self) -> None:
        for r in self._backend_rows:
            self.backends_group.remove(r)
        self._backend_rows = []
        try:
            items = json.loads(self.svc.call("ListBackends")[0])
        except GLib.Error:
            items = []
        for it in items:
            r = Adw.ActionRow(title=GLib.markup_escape_text(it["description"]),
                              subtitle=GLib.markup_escape_text(tr("disponível") if it["ok"] else it["reason"]))
            r.add_prefix(Gtk.Image.new_from_icon_name(
                "emblem-ok-symbolic" if it["ok"] else "action-unavailable-symbolic"))
            self.backends_group.add(r)
            self._backend_rows.append(r)

    def _load_log(self) -> None:
        try:
            items = json.loads(self.svc.call("GetLog")[0])
        except GLib.Error:
            items = []
        buf = self.log_view.get_buffer()
        buf.set_text("\n".join(f"{i['t']} {i['msg']}" for i in items[-200:]))
        self._fill_backends()

    def _append_log(self, level: str, msg: str) -> None:
        buf = self.log_view.get_buffer()
        buf.insert(buf.get_end_iter(), ("\n" if buf.get_char_count() else "")
                   + time.strftime("%H:%M:%S ") + msg)
        if buf.get_line_count() > 400:
            start = buf.get_start_iter()
            end = buf.get_iter_at_line(buf.get_line_count() - 300)[1]
            buf.delete(start, end)
        adj = self.log_scroll.get_vadjustment()
        GLib.idle_add(lambda: adj.set_value(adj.get_upper()) and False)

    def autostart(self) -> None:
        """Abrir o programa já liga o servidor (instalar + abrir = pronto para usar)."""
        if not self._status.get("running"):
            self._on_toggle(None)
        self.connect("close-request", self._on_close)

    def _on_close(self, _win) -> bool:
        if self._status.get("running"):
            n = Gio.Notification.new(tr("O ExtraScreen continua ligado"))
            n.set_body(tr("Os aparelhos podem continuar conectando. Abra o ExtraScreen para desligar."))
            self.get_application().send_notification("segundo-plano", n)
        return False

    # ------------------------------------------------------------------ eventos
    def _on_signal(self, name: str, args) -> None:
        if name == "StatusChanged":
            self.refresh_status(json.loads(args[0]))
        elif name == "ApprovalRequested":
            self._ask_approval(args[0], json.loads(args[1]))
        elif name == "LogMessage":
            self._append_log(args[0], args[1])

    def _ask_approval(self, req: str, info: dict) -> None:
        d = Adw.AlertDialog.new(tr("Permitir este dispositivo?"),
                                tr("{nome} ({sistema}, {endereco}) quer usar este computador como tela.",
                                   nome=info.get("device_name"), sistema=info.get("os"),
                                   endereco=info.get("peer", "").split(":")[0]))
        d.add_response("deny", tr("Recusar"))
        d.add_response("allow", tr("Permitir uma vez"))
        d.add_response("always", tr("Sempre permitir"))
        d.set_response_appearance("deny", Adw.ResponseAppearance.DESTRUCTIVE)
        d.set_response_appearance("always", Adw.ResponseAppearance.SUGGESTED)
        d.set_default_response("always")
        d.connect("response", lambda _d, resp: self.svc.call_async(
            "AnswerApproval", "sbb", (req, resp in ("allow", "always"), resp == "always"),
            lambda *_: self.refresh_config() if resp == "always" else None))
        self._pending_dialogs[req] = d
        d.present(self)
        self.present()

    def _on_toggle(self, _btn) -> None:
        self.toggle_btn.set_sensitive(False)
        if _btn is None and self._status.get("running"):
            self.toggle_btn.set_sensitive(True)
            return

        def done(result, err):
            self.toggle_btn.set_sensitive(True)
            if err:
                self._toast(err)
            elif result and len(result) == 2 and not result[0]:
                self._toast(result[1])
            self.refresh_status()
        if self._status.get("running"):
            self.svc.call_async("Stop", None, (), done)
        else:
            self.svc.call_async("Start", None, (), done)

    def _on_setting_changed(self, *_args) -> None:
        if self._loading:
            return
        self._update_sensitivity()
        mon_i = self.mon_row.get_selected()
        data = {
            "mode": MODES[self.mode_row.get_selected()][0],
            "position": POSITIONS[self.pos_row.get_selected()][0],
            "monitor": self._monitors[mon_i] if 0 <= mon_i < len(self._monitors) else "",
            "resolution": RESOLUTIONS[self.res_row.get_selected()][0],
            "fps": int(self.fps_row.get_value()),
            "quality": int(self.quality_row.get_value()),
            "encoder": ENCODERS[self.enc_row.get_selected()][0],
            "bitrate_kbps": int(self.bitrate_row.get_value()),
            "approval": APPROVALS[self.approval_row.get_selected()][0],
            "input_enabled": self.input_row.get_active(),
            "touch_mode": TOUCH_MODES[self.touch_row.get_selected()][0],
            "start_on_login": self.login_row.get_active(),
            "usb_android": self.usb_row.get_active(),
            "allow_public": self.public_row.get_active(),
            "server_name": self.name_row.get_text().strip(),
            "port": int(self.port_row.get_value()),
        }
        if data["start_on_login"] != self._cfg.get("start_on_login"):
            self._set_autostart(data["start_on_login"])
        self._cfg.update(data)
        self._loading = True
        try:
            self._select_profile_widget(profiles.matching_profile(self._cfg))
        finally:
            self._loading = False
        self.svc.set_config(data, lambda _r, err: self._toast(err) if err else None)

    def _set_autostart(self, enabled: bool) -> None:
        if not shutil.which("systemctl"):
            return
        subprocess.run(["systemctl", "--user", "enable" if enabled else "disable", "extrascreen.service"],
                       capture_output=True, check=False)

    def _on_install_codecs(self, _banner) -> None:
        from pathlib import Path
        installed = Path("/usr/libexec/extrascreen/install-codecs")
        source = Path(__file__).resolve().parents[3] / "helper" / "install-codecs"
        helper = installed if installed.exists() else source
        self.codec_banner.set_button_label(tr("Instalando…"))
        self.codec_banner.set_sensitive(False)
        try:
            proc = Gio.Subprocess.new(["pkexec", str(helper)],
                                      Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_MERGE)
        except GLib.Error as e:
            self._codecs_done(False, e.message)
            return

        def finished(p, res):
            try:
                _ok, out, _err = p.communicate_utf8_finish(res)
            except GLib.Error as e:
                self._codecs_done(False, e.message)
                return
            if p.get_exit_status() == 126:
                self._codecs_done(False, tr("instalação cancelada"))
                return
            try:
                data = json.loads((out or "").strip().splitlines()[-1])
            except (ValueError, IndexError):
                data = {"ok": False, "error": (out or tr("falha desconhecida")).strip()[-200:]}
            self._codecs_done(bool(data.get("ok")), data.get("error", ""))
        proc.communicate_utf8_async(None, None, finished)

    def _codecs_done(self, ok: bool, err: str) -> None:
        self.codec_banner.set_button_label(tr("Instalar codecs"))
        self.codec_banner.set_sensitive(True)
        if not ok:
            self._toast(tr("Não foi possível instalar os codecs: {erro}", erro=tr(err)))
            return
        self.svc.call_async("RefreshCodecs", None, (), lambda *_: (
            self._toast(tr("Codecs instalados: as próximas conexões usam H.264")), self.refresh_status()))

    def _on_firewall(self, _btn) -> None:
        self._toast(tr("Liberando a porta no firewall…"))
        self.svc.call_async("OpenFirewall", None, (), lambda r, err: self._toast(err or (r[0] if r else "")),
                            timeout=120000)

    def _copy(self, text: str) -> None:
        self.get_clipboard().set(text)
        self._toast(tr("{texto} copiado", texto=text))

    def _toast(self, msg: str) -> None:
        if msg:
            self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(msg), timeout=4))

    def _tick(self) -> bool:
        if self._status.get("clients"):
            self.refresh_status()
        return True


def _save_screenshot(win: "MainWindow", path: str) -> bool:
    """Depuração: EXTRASCREEN_SCREENSHOT=arquivo.png [EXTRASCREEN_PAGE=aba] salva a janela e sai."""
    gi.require_version("Graphene", "1.0")
    from gi.repository import Graphene
    w, h = win.get_width(), win.get_height()
    snap = Gtk.Snapshot()
    Gtk.WidgetPaintable.new(win).snapshot(snap, w, h)
    node = snap.to_node()
    if node is not None:
        tex = win.get_native().get_renderer().render_texture(node, Graphene.Rect().init(0, 0, w, h))
        tex.save_to_png(path)
    win.get_application().quit()
    return False


class ExtraScreenApp(Adw.Application):
    def __init__(self):
        import os
        flags = Gio.ApplicationFlags.DEFAULT_FLAGS
        if os.environ.get("EXTRASCREEN_SCREENSHOT"):
            flags |= Gio.ApplicationFlags.NON_UNIQUE  # captura de depuração em paralelo
        super().__init__(application_id=APP_ID, flags=flags)
        self.svc = ServiceClient()
        self.win: MainWindow | None = None

    def do_activate(self):
        _register_icons()
        if self.win is None:
            try:
                self.svc.connect()
            except Exception as e:  # noqa: BLE001
                d = Adw.AlertDialog.new(tr("Não foi possível iniciar o serviço"), str(e))
                d.add_response("ok", tr("Fechar"))
                w = Adw.ApplicationWindow(application=self)
                d.connect("response", lambda *_: self.quit())
                w.present()
                d.present(w)
                return
            try:
                set_language(self.svc.config().get("language", "auto"))
            except GLib.Error:
                pass
            self.win = MainWindow(self)
            import os
            if not os.environ.get("EXTRASCREEN_SCREENSHOT"):
                self.win.autostart()
        self.win.present()
        import os
        page = os.environ.get("EXTRASCREEN_PAGE")
        if page:
            self.win.stack.set_visible_child_name(page)
        shot = os.environ.get("EXTRASCREEN_SCREENSHOT")
        if shot:
            GLib.timeout_add(1500, _save_screenshot, self.win, shot)


def main() -> int:
    set_language()
    return ExtraScreenApp().run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
