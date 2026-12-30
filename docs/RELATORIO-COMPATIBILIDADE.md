# Relatório de compatibilidade com Android e iOS

Legenda: **TESTADO** = verificado em aparelho/app real, com evidência no log;
**PARCIAL** = parte verificada; **NÃO TESTADO** = implementado sem teste real;
**NÃO IMPLEMENTADO**.

## 1. Como a compatibilidade foi obtida

O protocolo dos clientes spacedesk foi reconstruído por análise de interoperabilidade
(autorizada pela EULA, §§ 69d(3) e 69e UrhG) do app Android 2.1.37 com o **REA**
(`inspect-android-package`, `search-android-classes`, `inspect-android-class/method`) e o
JADX, e conferido com o visualizador HTML5 público. Resultado relevante para a
viabilidade:

* a criptografia é **opcional e decidida pelo servidor**; sem ela a sessão é TCP puro;
* não há verificação de licença nem chave privada do fabricante no aperto de mão;
* o app iOS usa o mesmo protocolo (sistema = 4, versão 4.8), confirmado em teste real.

Por isso foi possível fazer um servidor Linux que atende os **apps oficiais**, sem app
alternativo no aparelho. Especificação em `PROTOCOLO.md`.

## 2. iPhone — app oficial spacedesk (iOS), testado em 15/10/2026

Aparelho: iPhone com tela de 1792×828 (identificação enviada pelo app: `iPhone (IOS,
DISPLAY_MONITOR) v4.8 1792x828 fps=30 licença=1`).

| Recurso | Situação | Evidência |
|---|---|---|
| Descoberta automática pela Wi-Fi | **TESTADO** | pedidos de um endereço da rede local; servidor listado no app |
| Descoberta e conexão pelo cabo USB (Acesso Pessoal) | **TESTADO** | pedidos e sessões de 172.20.10.x via interface USB `enx…` |
| Conexão por IP manual | não testado no iPhone (testado no app Android do emulador) | — |
| Vídeo H.264 (VA-API e x264) | **TESTADO** | milhares de quadros confirmados pelo app (ex.: 2286/2286) |
| Vídeo JPEG (sem codecs H.264) | **TESTADO** | 965 enviados / 952 confirmados em 30 s |
| Perfis de resolução (nativa, 720p, 1080p) | **TESTADO** | ver `RELATORIO-DESEMPENHO.md` |
| Toque do aparelho → mouse do PC | **TESTADO** (recepção) | 441 eventos de toque decodificados (ex.: x=197 y=27 em 896×414, "encostou") |
| Clique no lugar certo do PC | PARCIAL | eventos e mapeamento testados; confirmação visual pendente com o usuário |
| Aprovação de aparelho novo (notificação) | **TESTADO** | aprovado pelo usuário; "Sempre permitir" gravou o InstanceID |
| Reconexão automática | **TESTADO** | após reiniciar o servidor o app voltou em < 1 s, sem nova aprovação |
| Espelhar monitor (X11) | **TESTADO** | sessões com eDP-1 espelhado |
| Tela estendida (X11, saída HDMI livre) | PARCIAL | criada pela versão instalada 0.1.0 (HDMI-1, 1792×828, 252/253 quadros confirmados); a sobreposição encontrada foi corrigida na 0.1.2, que ainda precisa do reteste com o iPhone |
| Ícone USB / Wi-Fi na interface | **TESTADO** | captura da janela com o iPhone via USB |
| Teclado do app | NÃO TESTADO | implementado (códigos virtuais e Unicode) |
| Caneta | NÃO TESTADO | implementado |
| Rotação do aparelho | NÃO TESTADO | servidor troca a resolução quando o app reenvia a identificação |
| Áudio | NÃO IMPLEMENTADO | — |
| Senha/criptografia (TLS-PSK) | NÃO IMPLEMENTADO | — |

## 3. Android — app oficial spacedesk 2.1.37

| Recurso | Situação | Evidência |
|---|---|---|
| Instalação do XAPK (`adb install-multiple`) | **TESTADO** (emulador Android 14) | `Success` |
| Descoberta unicast / nome do servidor na lista | **TESTADO** (emulador) | app listou o nome do computador |
| Conexão por IP manual e identificação | **TESTADO** (emulador) | `sdk_gphone64_x86_64 (ANDROID…) v4.8 2400x1080 fps=60` |
| Imagem | **NÃO CONFIRMADO** | o app abre a tela de exibição, mas o decodificador do emulador (`c2.goldfish` e `c2.android.avc.decoder` com GPU por software) não entregou quadros (`No output buffer available after waiting`); é limitação do emulador sem GPU; a imagem foi confirmada depois em tablet físico, pela Wi-Fi (3.1) e pelo cabo USB |
| Descoberta por broadcast na Wi-Fi | NÃO TESTADO (o emulador fica atrás de NAT) | — |
| USB (Android Open Accessory) | **TESTADO** (0.1.14, tablet físico SM-X210, Android 16, app 2.1.38, sessão X11) | imagem confirmada pelo usuário em 30/12/2026; 668 quadros enviados e confirmados em JPEG 1152×720; toque recebido; H.264 pelo cabo não testado |

Ajuste feito por causa do Android: o vídeo passou a usar o perfil H.264
**constrained-baseline** (sem reordenação de quadros), o mais compatível com o
MediaCodec, que o app usa entregando uma única slice por quadro.

### 3.1 Tablet Android físico (Galaxy Tab A9+ SM-X210) na sessão Wayland — 19/10/2026

| Recurso | Situação | Evidência |
|---|---|---|
| Tela adicional pelo monitor virtual do GNOME | **TESTADO** | `monitor virtual do GNOME criado (nó PipeWire 83) para SM-X210`; 1920×1200 em JPEG (pedido pelo app) |
| Toque | **CORRIGIDO na 0.1.11**, reteste com o tablet pendente | na 0.1.10 os toques chegavam (132 eventos) mas o GNOME recusava todos: parâmetros na ordem errada (`(usdd)` em vez de `(sudd)`); com a correção o GNOME aceita toque, movimento e soltura (teste no GNOME real) |
| Cursor onde o dedo toca | **CORRIGIDO na 0.1.12**, reteste com o tablet pendente | toque agora vira mouse (cliques, arrasto, clique direito ao segurar, rolagem com dois dedos); cursor conferido nos quadros do monitor virtual |
| Reconexão | **CORRIGIDO na 0.1.11** | o GNOME remove o monitor virtual quando o vídeo para; a 0.1.10 tentava reaproveitar a tela já removida e entrava em ciclo (`target not found`, 33 tentativas); agora o monitor é recriado |

## 4. Navegador (sem app)

Página em `http://IP-DO-PC:28252/`, com o mesmo protocolo via WebSocket e decodificação
por WebCodecs (H.264) ou JPEG. **PARCIAL**: página servida e carregada no navegador
embutido; sessão completa pelo navegador ainda não testada em aparelho.

## 5. Conclusão

* **iOS/iPadOS:** compatível com o app oficial para espelhar e para a tela adicional
  (a tela adicional ainda precisa do reteste final da correção de posição), com
  descoberta automática por Wi-Fi e por cabo USB.
* **Android:** o protocolo é o mesmo e a imagem foi confirmada em tablet físico
  (SM-X210), em JPEG, pela Wi-Fi e pelo cabo USB. Falta testar H.264 em aparelho físico.
