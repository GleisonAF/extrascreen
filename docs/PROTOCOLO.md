# Protocolo dos clientes spacedesk (SMPL 4.8) — especificação de interoperabilidade

Este documento descreve, com palavras próprias, o protocolo de rede usado pelos
aplicativos visualizadores do spacedesk. Ele foi reconstruído a partir de:

* análise estática do aplicativo Android `ph.spacedesk.beta` **2.1.37** (versionCode 178),
  feita com o **REA** (`inspect-android-package`, `search-android-classes`,
  `inspect-android-class/method`) e com o JADX 1.5.6;
* comparação com o visualizador HTML5 oficial (JavaScript público, protocolo 4.8);
* testes reais com o app oficial para **iOS** (iPhone, 15/10/2026) e com o cliente de
  teste `tests/fake_client.py`.

A EULA do spacedesk permite a descompilação nos termos dos §§ 69d(3) e 69e da lei
alemã de direitos autorais (interoperabilidade). Nenhum código do spacedesk foi
copiado: o ExtraScreen é uma implementação independente.

Convenções: todos os inteiros são **little-endian**; "i32" = inteiro de 32 bits com
sinal, "u16" = 16 bits sem sinal. Offsets em bytes.

## 1. Transporte

| Item | Valor |
|---|---|
| Porta TCP (sessão) | **28252** (fixa no cliente; não é configurável no app) |
| Porta UDP (descoberta) | **28252** |
| Opções de socket do cliente | `TCP_NODELAY`, tráfego classe 0xE0 |
| Criptografia | opcional, decidida pelo **servidor** no anúncio (bit 0x10) |

### 1.1 Criptografia opcional (TLS 1.3 com PSK)

Se o anúncio do servidor tiver o bit `0x10`, o cliente pede ao usuário uma senha
(guardada por servidor) e abre **TLS 1.3** com chave pré‑compartilhada (biblioteca
Bouncy Castle):

* identidade PSK: `Client_identity`;
* chave PSK: `hex_decode(senha + "1A" * 16)` — a senha digitada é tratada como
  texto hexadecimal;
* suíte oferecida: `TLS_CHACHA20_POLY1305_SHA256` (0x1303) em TLS 1.3, ou
  `TLS_ECDHE_PSK_WITH_CHACHA20_POLY1305_SHA256` (0xCCAC) no modo TLS 1.2.

Sem o bit, a sessão é TCP puro. **O ExtraScreen anuncia sem criptografia** (o tráfego
fica na rede local; o acesso é controlado por aprovação de dispositivos).

## 2. Descoberta

1. O cliente envia, por **broadcast** em cada interface (5 vezes) e em unicast para
   servidores já conhecidos, o datagrama UDP de 21 bytes `SPACEDESK-NET-CLIENT\0`
   para a porta 28252.
2. O servidor responde **para o endereço/porta de origem** com um anúncio de **308 bytes**:

| Offset | Tipo | Conteúdo |
|---|---|---|
| 0 | 256 bytes | nome do servidor em UTF‑16LE, completado com zeros |
| 256 | u32 | IPv4 como inteiro big‑endian gravado em little‑endian (o cliente substitui pelo IP de origem do datagrama) |
| 260 | i32 | porta TCP |
| 264 | i32 | tipo de sistema do servidor (0 desconhecido … 10 Windows 11, 11 macOS) |
| 280 | u32 | flags de capacidade: `0x03` caneta, `0x08` outro recurso de entrada, `0x10` criptografia |

O app mostra "nome (sistema)" quando `flags & 3 == 3` e o sistema é conhecido.

## 3. Cabeçalho comum (128 bytes)

| Offset | Tipo | Conteúdo |
|---|---|---|
| 0 | i32 | tipo do pacote |
| 4 | i32 | quantidade de bytes que seguem o cabeçalho |
| 8…124 | — | campos específicos do tipo |

Tipos:

| Valor | Nome | Direção |
|---|---|---|
| 0 | IDENTIFICATION | cliente → servidor |
| 1 | PING | ambos |
| 2 | FRAMEBUFFER | servidor → cliente |
| 3 | VISIBILITY | servidor → cliente |
| 4 | DISPLAY_SETTINGS | servidor → cliente |
| 5 | (não usado) | — |
| 6 | EVT_DISPLAY_SETTINGS (pausa/retoma) | cliente → servidor |
| 7 | FLOW_CONTROL_ACK | cliente → servidor |
| 8 | DISCONNECT | ambos |
| 9 | ROTATION | cliente → servidor |
| 10 | EVT_INPUT_MOUSE | cliente → servidor |
| 11 | EVT_INPUT_KEYBOARD | cliente → servidor |
| 12 | EVT_INPUT_TOUCH | cliente → servidor |
| 13 | EVT_INPUT_PEN | cliente → servidor |
| 14 | AUDIO | servidor → cliente (conexão de áudio separada) |

O cliente **rejeita** pacotes do servidor com dados extras que não sejam FRAMEBUFFER.

## 4. Sessão

1. Cliente conecta (timeout 5 s) e envia **IDENTIFICATION** com 334 bytes de dados.
2. Servidor envia **VISIBILITY = 1** e começa a enviar **FRAMEBUFFER**.
3. A cada quadro H.264 recebido, o cliente responde **FLOW_CONTROL_ACK** (para MJPEG,
   ao fim de cada quadro completo).
4. O cliente tem um *watchdog*: verifica a cada 10 s e desconecta (com reconexão
   automática) se ficar **20 s** sem receber FRAMEBUFFER, VISIBILITY ou PING. O
   servidor deve enviar **PING** periodicamente quando a tela está parada.
5. PING do servidor com opção `ECHO_REQUEST` (1) no offset 12 → cliente responde
   PING com `ECHO_REPLY` (2).
6. Ao sair, o cliente envia DISCONNECT (motivo no offset 8: 0 normal, 1/2 falha do
   decodificador H.264). O servidor pode enviar DISCONNECT com motivo próprio
   (0 normal, 1 sem memória, 2 erro, 3 falha ao iniciar encoder, 4 falha de codificação).
7. Uma segunda conexão com tipo de cliente AUDIO (3) pode ser aberta para áudio.

### 4.1 IDENTIFICATION (cliente → servidor)

| Offset | Tipo | Conteúdo |
|---|---|---|
| 8 / 12 | i32 | versão do protocolo: **4 / 8** |
| 16 | i32 | tipo de cliente: 0 monitor, 1 navegador, 3 áudio |
| 20 | i32 | sistema: 3 Android, 4 iOS, 1/2 Windows |
| 24 | i32 | compressão base (sempre 3 = MJPEG) |
| 28 | i32 | subamostragem JPEG (0 4:4:4, 1 4:2:2, 2 4:2:0) |
| 32 | i32 | qualidade de imagem (padrão 60) |
| 36 | u16 | compressão preferida: 3 MJPEG, 4 H.264, 5 "escolher a melhor" |
| 38 | u16 | 1 |
| 44 | u16 | quadros por segundo máximos (padrão 60; o iPhone testado pediu 30) |
| 46 | u16 | opções (4 ou 6) |
| 48 | i32 | quantidade de resoluções (1) |
| 52 | 9 × i32 | larguras |
| 88 | 9 × i32 | alturas |
| 124 | i32 | licença do app (1 = não comercial) |

Dados (334 bytes): 0–78 **InstanceID** (GUID do app, UTF‑16LE), 78–334 **nome do
aparelho** (UTF‑16LE). Uma IDENTIFICATION **sem dados** (tamanho 0) é reenviada para
anunciar nova resolução (ex.: rotação).

Se o app preferir H.264 mas o decodificador do aparelho não suportar a resolução,
ele pede MJPEG.

### 4.2 FRAMEBUFFER (servidor → cliente)

| Offset | Tipo | Conteúdo |
|---|---|---|
| 8 / 12 | i32 | largura / altura do quadro |
| 16 | i32 | pitch (precisa ser > 0) |
| 20 | i32 | formato de cor |
| 24…36 | 4 × i32 | retângulo atualizado x1, y1, x2, y2 |
| 40 | i32 | compressão: 4 H.264, 3 MJPEG |
| 44 | i32 | subamostragem JPEG |
| 48 | i32 | qualidade, **1…100** (validada também para H.264) |
| 64 | i32 | fragmento: 0 último pedaço do quadro, 1 há mais pedaços |

Seguem os dados comprimidos. Regras para **H.264** (Android usa MediaCodec):

* cada pacote leva uma *access unit* em formato Annex‑B;
* o cliente extrai SPS/PPS do próprio pacote para configurar o decodificador e o
  reinicia se eles mudarem → enviar SPS+PPS antes de cada IDR;
* o cliente entrega ao decodificador **apenas a primeira slice** (NAL 1 ou 5) →
  o encoder deve gerar **uma slice por quadro**;
* mudança de largura/altura reinicia o decodificador.

Para **MJPEG**, o quadro pode ser dividido em até 4 fragmentos decodificados em paralelo.

### 4.3 Entrada (cliente → servidor)

Todas as coordenadas estão em pixels da área de exibição do cliente; a largura/altura
de referência vem no próprio pacote.

* **Toque (12):** 8 x, 12 y, 16/20 largura/altura de referência, 24 (u16) flags,
  26 (u16) id do dedo, 28 tempo em ms, 32 quantidade de pontos extras (até 6), cada
  um em `36 + 12·i`: x, y, (u16) flags, (u16) id. Flags no modo toque: `2|1` encostou,
  `4|1` soltou, `1` movimento; no modo "mouse": 2 encostou, 4 soltou, 0 movimento.
* **Caneta (13):** 8/12 referência, 16/20 x/y em float, 32 pressão (float),
  36 (byte) 1 = em contato, 39 (byte) 1 = saiu do alcance.
* **Mouse (10):** 8 x, 12 y, 16 roda, 20 flags (2/4 esquerdo, 8/16 direito,
  32/64 meio, 0x800 roda, 0x8000 absoluto). O app usa para o clique direito
  (toque longo).
* **Teclado (11):** 8 código virtual (padrão Windows), 12 caractere Unicode,
  16 flags (1 estendida, 2 soltou, 4 Unicode, 8 scancode).
* **Rotação (9):** 8 orientação.
* **EVT_DISPLAY_SETTINGS (6):** 8 estado: 1 pausa, 2 retoma.

### 4.4 Android pelo cabo USB (Android Open Accessory)

O app não oferece uma opção de cabo: ao abrir (ou ao receber `USB_ACCESSORY_ATTACHED`) ele
procura um acessório e inicia a sessão sozinho.

* Textos exigidos: fabricante `datronicsoft`, modelo `spacedesk`, versão `1.0`, descrição
  terminada em ` (spacedesk)`. No XML do APK a versão é um número (float 1.0), que o JADX
  mostra como `1`; o Android compara com o texto `1.0`.
* Com os textos certos o Android oferece abrir o app e já concede a permissão. Se o próprio
  app precisar pedi-la, ele trava depois do "Permitir": usa um `PendingIntent` imutável e a
  resposta chega sem os dados. A permissão fica concedida; fechar e abrir o app resolve.
* Pedidos de controle do computador: 51 (versão), 52 (textos, um por índice), 53 (iniciar).
  O aparelho volta como `18d1:2d00` (ou `2d01` com a depuração USB).
* Pelo par de endpoints *bulk* passam os mesmos pacotes da sessão TCP. O driver do Android
  descarta o que exceder cada leitura e o app lê 128 bytes e depois os dados: **cabeçalho
  e dados precisam ir em transferências separadas**.
* O app envia uma IDENTIFICATION sem dados e em seguida a completa.
* O app responde todo PING com `ECHO_REPLY`.

## 5. Limitações conhecidas desta especificação

* O significado exato de alguns campos (formato de cor no offset 20, opções no offset
  46 da identificação, bit 0x08 do anúncio) foi inferido; os valores usados pelo
  ExtraScreen funcionam com os clientes testados.
* O app iOS não pôde ser descompilado (distribuição criptografada da App Store); a
  compatibilidade foi verificada por teste real, e ele usa os mesmos valores (sistema = 4).
* Áudio (conexão separada, cabeçalho tipo 14) não foi implementado.
* No iPhone, o Acesso Pessoal por cabo cria uma rede IP comum e funciona
  pelo caminho normal.
