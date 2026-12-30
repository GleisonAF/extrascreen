# Relatório de desempenho e limitações

Máquina: Dell G3 3500 (Intel i7 10ª geração, 12 threads, Intel UHD 630 + GTX 1660 Ti),
Ubuntu 24.04.5, sessão X11. Todos os números abaixo foram **medidos**; cada linha diz
em que condição.

## 1. Consumo do servidor

Servidor espelhando o monitor do notebook (1920×1080) para 1792×828 a 30 qps,
cliente de teste local, 20 s de medição (`/proc/<pid>/stat`), 15/10/2026:

| Codificação | CPU (% de 1 núcleo) | Memória (RSS) | Quadros/s | Taxa de dados |
|---|---|---|---|---|
| H.264 por hardware (VA-API) | 34 % | 66 MB | 28,6 | ~1,6 Mbit/s |
| H.264 por software (x264) | 45 % | 54 MB | 27,5 | ~3,6 Mbit/s |
| JPEG (sem codecs instalados) | 39 % | 49 MB | 28,6 | ~39,6 Mbit/s |

34 % de um núcleo equivale a cerca de 3 % do processador inteiro (12 threads). A maior
parte do custo é a captura e a escala da imagem (feitas na CPU); a codificação VA-API
roda na GPU Intel. A taxa de dados do H.264 varia com o conteúdo: tela parada fica
abaixo de 0,3 Mbit/s; vídeo em tela cheia chega a 2–3 Mbit/s.

## 2. Atraso e fluidez com o iPhone (app oficial spacedesk, iOS)

Medido com o iPhone ligado por cabo (Acesso Pessoal USB, rede 172.20.10.0/28). "Envio →
confirmação" é o tempo entre o servidor enviar um quadro e o app confirmar que o
processou (FLOW_CONTROL_ACK); inclui rede, decodificação e o processamento do app.

| Configuração | Quadros/s entregues | Envio → confirmação | Descartes |
|---|---|---|---|
| Versão inicial (até 3 quadros em voo + fila de 6) | ~25 | não medido | ~2,7 quadros/s |
| 2 quadros em voo, descarte antes de codificar | ~24 | ~78 ms | 0 |
| **1 quadro em voo (padrão atual)**, tela parada | 29 | ~9 ms | 0 |
| **1 quadro em voo**, tela em movimento, resolução nativa | ~28 | ~43 ms | 0 |
| 720p (1558×720) | ~29 | ~42 ms | 0 |
| 1080p (2336×1080, acima da tela do iPhone) | ~17 | ~70 ms | 0 |
| JPEG nativo | ~30 | não medido | 0 |

RTT da rede (PING) pelo cabo USB: 0,6–1,3 ms.

Atraso total percebido (estimado, não medido com câmera): espera da captura (0–33 ms)
+ codificação (~5 ms) + rede (~1 ms) + app (~40 ms em movimento) ≈ 50–80 ms.

Correções feitas a partir dessas medições:

* **Descarte antes de codificar**: quando o app ainda não confirmou o quadro anterior, a
  captura nova é descartada antes do encoder; nunca se acumulam quadros codificados e o
  que é enviado é sempre a imagem mais recente.
* **1 quadro em voo**: reduziu o tempo até a confirmação de ~78 ms para ~43 ms (em
  movimento) mantendo ~28 quadros/s.
* **Remoção do `videorate`**: ele segurava um quadro (≈33 ms a 30 qps).
* **Espera inicial de 0,5 s**: o app iOS não confirma os primeiros quadros enquanto
  prepara a tela; o servidor reenvia um IDR em vez de esperar 3 s.

## 2.1 Ritmo de 30 quadros/s (versão 0.1.5)

Cliente de teste recebendo 1792×828 com alvo de 30 qps; a confirmação de cada quadro é
atrasada para simular o cabo (0–15 ms) e a Wi-Fi (+50 ms, como medido no iPhone via
Acesso Pessoal). "Desvio" = variação do intervalo entre quadros (menor = mais regular).

| Versão | Cabo (0 ms) | iPhone pelo cabo (15 ms) | Wi-Fi (+50 ms) |
|---|---|---|---|
| 0.1.3 (1 quadro em voo fixo) | 29,9 qps, desvio 14 ms | — | **13,7 qps** |
| 0.1.5 (janela pelo ciclo completo + margem) | 29,6 qps, desvio 14 ms | 29,4 qps, desvio 14 ms | **29,5 qps**, desvio 12 ms |

No iPhone real pela Wi-Fi a 0.1.3 entregava ~11,6 qps (RTT 6–29 ms). A janela agora é
calculada pelo ciclo completo do quadro (codificação no PC + rede + app) mais meio
intervalo de folga: 1 quadro no cabo com o app respondendo rápido, 2–3 na Wi-Fi.

Medido também: a captura do X (`ximagesrc`) pedida a 60 qps entrega ~52 qps com buracos
de até ~117 ms — por isso a captura roda na taxa alvo e não ao dobro. A variação que
resta (desvio ~12–14 ms, pior ~90 ms) vem do servidor X ao entregar a imagem.

## 3. Limitações conhecidas

### Funcionais

* **Áudio** não implementado (o app spacedesk abre um canal de áudio separado; o
  servidor o aceita e o mantém ocioso).
* **Criptografia com senha** (TLS 1.3 PSK do spacedesk) não implementada: o tráfego é
  aberto na rede local. Mitigações: só redes privadas, aprovação por aparelho, firewall
  liberado só para redes locais.
* **USB do Android** (modo Android Open Accessory): só uma sessão curta medida
  (0.1.14, SM-X210, JPEG 1152×720): rede 1,7–3,7 ms, envio → confirmação 15–25 ms; ritmo
  máximo ainda não medido. No iPhone o cabo funciona pelo Acesso Pessoal (rede IP sobre USB).
* **Tela estendida no X11** depende de uma saída de vídeo livre na GPU que controla a
  tela (aqui: HDMI-A-1/2 da Intel). Máquinas sem saída livre só espelham no X11.
* **Wayland** (monitor virtual do GNOME): testado na sessão real com o tablet Android
  (TESTES.md 5.7). O GNOME remove o monitor virtual quando o vídeo para, então, numa
  queda de conexão, as janelas que estavam nele voltam para a tela principal e o monitor
  é recriado quando o aparelho reconecta (no X11 a tela fica reservada por 30 s).
* O app Android oficial conectou e se identificou no emulador, mas o decodificador de
  vídeo do emulador não entrega quadros. Em tablet físico a imagem funciona, em JPEG;
  falta testar H.264.

### De desempenho

* O app iOS testado pede 30 quadros/s; o servidor respeita esse limite.
* Resoluções acima da tela do aparelho deixam o iPhone mais lento (~17 qps em 1080p).
* JPEG usa ~25× mais rede que H.264; em Wi-Fi 2,4 GHz pode travar.
* A VA-API desta GPU só aceita QP constante (sem controle de bitrate): a taxa de dados
  varia com o conteúdo.
* Com o emulador Android rodando ao mesmo tempo (CPU carregada), o iPhone caiu de 25
  para ~10 quadros/s; a captura e a escala na CPU competem com outras cargas pesadas.

### Problemas encontrados e corrigidos nos testes reais

| Problema | Causa | Correção |
|---|---|---|
| Atraso perceptível no celular | fila de até 9 quadros | descarte antes de codificar, 1 quadro em voo |
| Tela preta por segundos ao conectar | app iOS ignora os primeiros quadros | reenvio de IDR após 0,5 s |
| Encerrar o servidor travava com cliente conectado | `wait_closed()` do Python 3.12 espera as conexões | fecha as sessões antes |
| Tela fragmentada no celular (X11) | o GNOME empurrou o monitor externo sobre a tela nova; depois um erro do X derrubou o serviço e uma tela antiga ficou para trás | posições restauradas e tela nova na ponta; tratador de erros do X; captura acompanha a posição; limpeza de telas antigas |
