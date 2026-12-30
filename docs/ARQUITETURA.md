# Arquitetura do ExtraScreen

## Visão geral

```
 celular/tablet (app spacedesk)                 computador Linux
 ┌──────────────────────────┐   UDP 28252   ┌──────────────────────────────────────────┐
 │ descoberta (broadcast)   │◄────────────►│ net/discovery.py  (anúncio de 308 bytes) │
 │ sessão TCP 28252         │◄────────────►│ net/server.py     (sessão, ACK, PING)    │
 │  - IDENTIFICATION        │              │   │                                       │
 │  - FRAMEBUFFER (H.264)   │              │   ├─ display/*    (tela: estender/espelho)│
 │  - toque/teclado         │              │   ├─ video/pipeline.py (GStreamer H.264)  │
 └──────────────────────────┘              │   └─ input/*      (XTest / Mutter RD)     │
                                            │ service.py (D-Bus br.extrascreen.Server1)  │
                                            │ gui/app.py (GTK4/libadwaita)             │
                                            └──────────────────────────────────────────┘
```

O protocolo está descrito em [`PROTOCOLO.md`](PROTOCOLO.md). O código do ExtraScreen não
contém nem depende de componentes do spacedesk.

## Módulos

| Módulo | Função |
|---|---|
| `protocol/` | Codificação/decodificação das mensagens (sem I/O): cabeçalho de 128 bytes, identificação, quadros, eventos de entrada, anúncio de descoberta. |
| `net/discovery.py` | Responde ao `SPACEDESK-NET-CLIENT` em UDP 28252. |
| `net/server.py` | Servidor TCP e sessão de cada cliente: aprovação, criação da tela, pipeline, controle de fluxo (janela de 2 quadros, descarte e IDR em congestionamento), PING a cada 2 s, troca de resolução, pausa/retomada, reserva da tela por 30 s para reconexão. |
| `net/netutil.py` | Interfaces locais e política de acesso (só redes privadas). |
| `video/pipeline.py` | Pipeline GStreamer: fonte → escala com letterbox → taxa de quadros → H.264 (VA‑API na GPU Intel/AMD, ou x264) ou JPEG → appsink. Uma slice por quadro, SPS/PPS em cada IDR, IDR sob demanda. |
| `display/mutter_virtual.py` | GNOME Wayland: monitor virtual nativo (`RecordVirtual`) e espelho (`RecordMonitor`) via D‑Bus do Mutter, mais a sessão RemoteDesktop para entrada. Sem root. |
| `net/usb.py` | Cabo USB com o app Android: põe o aparelho em modo acessório (AOA) e leva os pacotes da sessão pelos endpoints *bulk* (usbfs). |
| `display/x11_forced.py` | X11: força um conector de vídeo livre (HDMI/DP sem cabo) via helper, cria um modo `xrandr` com a resolução do aparelho e posiciona a nova saída. |
| `display/mirror_x11.py` | X11: espelha um monitor existente (`ximagesrc`). |
| `display/registry.py` | Escolhe o backend conforme modo e sessão (estender > espelhar). |
| `helper/vdisplay-helper` | Único componente com root (via `pkexec` + polkit): liga/desliga conector DRM validado, regras `ufw` limitadas à rede privada. |
| `input/` | Converte toque/caneta/mouse/teclado: XTest (ctypes) no X11, RemoteDesktop do Mutter no Wayland. |
| `service.py` | Processo em segundo plano com API D‑Bus (`Start`, `Stop`, `GetStatus`, `SetConfig`, aprovação…), notificações de aprovação, log. |
| `gui/` | Interface GTK4/libadwaita (Início, Opções, Ajuda). |
| `i18n.py`, `locale/` | Idiomas. O texto em português é a chave; cada outro idioma tem um JSON em `locale/`. `scripts/check-translations.py` acusa o que falta. A página web tem a própria tabela em `web/index.html`. |
| `legacy.py` | Passagem do nome antigo (TelaExtra) para ExtraScreen, ao iniciar o serviço. |
| `config.py` | `~/.config/extrascreen/config.json`, com validação. |

## Escolhas e justificativas

* **Python + GStreamer**: tudo existe nos repositórios do Ubuntu 24.04; o trabalho pesado
  (captura, conversão, codificação) roda em C dentro do GStreamer; o pacote é
  `Architecture: all`.
* **Sem módulo de kernel por padrão** (decisão de projeto): o evdi exigiria DKMS e
  cadastro de chave MOK com Secure Boot. No Wayland o próprio GNOME cria o monitor
  virtual; no X11 é usada uma saída de vídeo livre.
* **Encoder**: a VA‑API da máquina de desenvolvimento (Intel UHD 630, driver iHD) não aceita controle
  de taxa CBR/VBR pelo gstreamer-vaapi; usa-se QP constante derivado da "qualidade".
* **Segurança**: o protocolo spacedesk sem senha não tem autenticação; por isso o
  servidor aceita só endereços privados e pede aprovação (notificação) para cada
  dispositivo novo (InstanceID), com lista de permitidos.

## Processos e threads

* `extrascreen-server --service`: laço asyncio (rede, sessões) na thread principal;
  laço GLib em uma thread auxiliar (D‑Bus, sinais do Mutter); GStreamer com threads
  próprias, que entregam quadros ao asyncio por `call_soon_threadsafe`.
* `extrascreen`: GTK4 na thread principal; fala com o serviço por D‑Bus. Instalado, o
  serviço é ativado sob demanda (`br.extrascreen.Server1.service` → `extrascreen.service`).
