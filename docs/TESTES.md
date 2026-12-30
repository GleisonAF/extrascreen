# Registro de testes

Resumo do que foi testado, em que condição e o que ainda falta. Os detalhes por recurso
estão em [`RELATORIO-COMPATIBILIDADE.md`](RELATORIO-COMPATIBILIDADE.md) e as medições em
[`RELATORIO-DESEMPENHO.md`](RELATORIO-DESEMPENHO.md).

**Ambiente:** Dell G3 3500 (Intel UHD 630 + GTX 1660 Ti), Ubuntu 24.04.5, GNOME 46,
Python 3.12, GStreamer 1.24, GTK 4.14, libadwaita 1.5, Secure Boot ativo.

## 1. Testes automatizados

```bash
scripts/test.sh
```

São 81 testes, sem precisar de aparelho:

| Arquivo | O que cobre |
|---|---|
| `test_protocol.py` | mensagens, cabeçalhos inválidos, anúncio de descoberta, eventos de entrada |
| `test_session.py` | sessão completa com cliente de teste, H.264 e JPEG, controle de fluxo, reconexão, política de endereços |
| `test_usb.py` | modo acessório do Android com aparelho simulado: vídeo íntegro, app fechado e reaberto, cabo retirado e religado, falta de permissão |
| `test_i18n.py` | traduções completas, escolha do idioma do sistema, orientações de erro em cada idioma |
| `test_legacy.py` | passagem do nome antigo: configuração, serviço, telas e início automático |
| `test_gestures.py` | toque convertido em clique, arrasto, clique direito e rolagem |
| `test_registry.py` | escolha entre estender e espelhar |

## 2. Testes com aparelhos reais

Feitos em versões de desenvolvimento, anteriores à 1.0.0, quando o programa ainda se chamava
TelaExtra. Os números 0.x neste documento e nos relatórios são dessas versões, que não estão mais
disponíveis para download.

| Data | Versão | Aparelho e sessão | Resultado |
|---|---|---|---|
| 15/10/2026 | 0.1.0 | iPhone, Wi-Fi e cabo, X11 | **OK**: descoberta, aprovação, H.264, JPEG, toque recebido e reconexão. A tela estendida ficou sobreposta ao monitor externo (corrigido na 0.1.2, sem reteste no iPhone) |
| 19/10/2026 | 0.1.8 | Galaxy Tab A9+ (SM-X210), Wi-Fi, X11 | **OK**: tela virtual restaurada quando o GNOME muda o modo dela |
| 19/10/2026 | 0.1.10 | SM-X210, Wi-Fi, Wayland | Imagem **OK**; toque e reconexão falharam (corrigidos na 0.1.11) |
| 19/10/2026 | 0.1.11 | SM-X210, Wi-Fi, Wayland | Toque **OK**; o cursor não aparecia (corrigido na 0.1.12) |
| 30/12/2026 | 0.1.13 | SM-X210, cabo USB, X11 | **Falhou**: a versão do acessório era `1` e o app exige `1.0` |
| 30/12/2026 | 0.1.14 | SM-X210 (Android 16, app 2.1.38), cabo USB, X11 | **OK**: imagem confirmada, 668 quadros enviados e confirmados em cerca de 30 s, JPEG 1152×720, toque recebido |

No emulador do Android 14, o app encontra o servidor e conecta, mas o decodificador de
vídeo do emulador não entrega quadros.

### Idiomas (0.2.0)

As três abas foram abertas nos quatro idiomas, com troca ao vivo e um serviço simulado. A troca
também foi conferida no serviço real, em um barramento D-Bus separado. As traduções **não foram
revisadas por falantes nativos**.

## 3. Ainda não testado

* H.264 em aparelho Android físico;
* cabo USB do Android em sessão longa, na sessão Wayland e com retirada do cabo durante o uso;
* cursor da 0.1.12 com o tablet no Wayland (conferido só nos quadros do monitor virtual);
* tela estendida com o iPhone depois da correção de posição;
* teclado do app, caneta e rotação do aparelho;
* sessão completa pelo navegador em um aparelho;
* a tela virtual cedendo a saída de vídeo a um monitor físico recém-ligado (X11);
* outras distribuições, outros ambientes gráficos e placas AMD.

Testou algum destes casos? Abra uma *issue* contando o resultado.

## 4. Problemas encontrados e suas causas

| Problema | Causa | Versão |
|---|---|---|
| Atraso perceptível | fila de quadros já codificados | descarte antes de codificar |
| Tela preta por segundos ao conectar o iPhone | o app iOS ignora os primeiros quadros | reenvio do quadro-chave após 0,5 s |
| Serviço caía ao mudar as telas (X11) | erro do X sem tratamento | 0.1.2 |
| Só 12 a 14 quadros/s na Wi-Fi | janela fixa de 1 quadro | 0.1.5 |
| Tela virtual sobre o monitor físico (X11) | o GNOME trocava o modo e a posição | 0.1.8 |
| Monitor físico sem sinal (X11) | HDMI e USB-C dividindo a mesma porta da placa | 0.1.9 |
| "Estender" recusava o aparelho sem saída livre | não caía no espelho | 0.1.10 |
| Toque ignorado no Wayland | ordem errada dos parâmetros enviados ao GNOME | 0.1.11 |
| Cursor invisível no Wayland | o GNOME esconde o cursor durante o toque nativo | 0.1.12 |
| Um segundo ExtraScreen removia a tela em uso do primeiro (X11) | a tela era tratada como sobra de uma execução antiga | 0.2.0 |
| Cabo USB do Android não conectava | modo acessório não implementado | 0.1.13 e 0.1.14 |
