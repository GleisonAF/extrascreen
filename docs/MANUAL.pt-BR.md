# ExtraScreen — manual do usuário

**Português** · [English](MANUAL.en.md) · [Español](MANUAL.es.md) · [简体中文](MANUAL.zh-CN.md)

O **ExtraScreen** transforma um celular ou tablet em uma **tela adicional** do seu
computador Linux, como o spacedesk faz no Windows. Ele funciona com os
**aplicativos oficiais do spacedesk** para Android e iPhone/iPad (você não precisa
instalar outro app no aparelho) e também com qualquer navegador moderno.

> O ExtraScreen é um projeto independente, sem vínculo com a datronicsoft
> (fabricante do spacedesk). O app spacedesk é usado apenas como visualizador.

## 1. Requisitos

* Ubuntu 24.04 (ou derivado) com GNOME, em sessão **Wayland** (padrão) ou **X11**.
* Computador e aparelho na **mesma rede** (Wi-Fi ou cabo), ou iPhone ligado por cabo
  com o **Acesso Pessoal** ativado, ou Android ligado por **cabo USB** (sem rede).
* No aparelho: app **spacedesk** (Google Play / App Store) ou um navegador
  (Chrome, Safari, Firefox).

## 2. Instalação

Baixe o arquivo `extrascreen_VERSÃO_all.deb` na [página de versões](https://github.com/GleisonAF/extrascreen/releases/latest) e
**dê dois cliques** nele. A Central de Aplicativos do
Ubuntu abre; clique em **Instalar** e digite sua senha. As dependências (GStreamer,
GTK, codecs) são baixadas automaticamente.

Pelo terminal, o equivalente é `sudo apt install ./extrascreen_VERSÃO_all.deb`.

A instalação já deixa tudo pronto:

* se o firewall (ufw) estiver ligado, a porta 28252 é liberada **somente para redes
  locais** (10.x, 172.16–31.x, 192.168.x);
* o componente que cria a tela adicional no X11 é autorizado para o usuário da sessão
  (não pede senha a cada uso).

Para remover: `sudo apt remove extrascreen` (as regras de firewall também são removidas).

### Vindo do TelaExtra

O ExtraScreen se chamava TelaExtra até a versão 0.2.0. Feche o TelaExtra e instale o pacote novo
pelo terminal, na pasta do arquivo; ele substitui o antigo e mantém suas configurações:

```bash
sudo apt install ./extrascreen_*_all.deb
```

## 3. Uso

1. Abra **ExtraScreen** no menu de aplicativos. O servidor **liga automaticamente**.
2. No aparelho, abra o app **spacedesk**. O nome do computador aparece na lista;
   toque nele.
   * Se não aparecer, toque em **+** (adicionar servidor) e digite um dos endereços
     mostrados no ExtraScreen (por exemplo `192.168.0.10`).
3. Na primeira vez de cada aparelho, o computador mostra o aviso **"Novo dispositivo
   quer usar esta tela"**: escolha **Sempre permitir**. Nas próximas vezes ele conecta
   direto.
4. Pronto: o aparelho passa a mostrar a tela.

Fechar a janela **não desliga** o servidor: ele continua em segundo plano (um aviso
confirma isso) e os aparelhos podem reconectar. Para desligar, abra o ExtraScreen e clique
em **Desligar**.

Na lista do ExtraScreen, cada aparelho mostra como está ligado: ícone de **Wi-Fi** ou de
**USB** (iPhone com Acesso Pessoal ou Android pelo cabo).

### Android pelo cabo USB

O app spacedesk **não tem um botão "conectar pelo cabo"**: a sessão abre sozinha quando o
computador se apresenta ao Android como acessório "spacedesk". O ExtraScreen faz isso.

1. Deixe o ExtraScreen ligado e a opção **Opções → Conectar Android pelo cabo USB** ativa.
2. Com a tela do aparelho **desbloqueada**, ligue o cabo (um cabo de dados, não só de carga).
3. O Android pergunta se quer abrir o **spacedesk** para o acessório: aceite (marque
   "sempre" para não perguntar de novo). A tela aparece sozinha.

Saiu do app com o cabo ligado? Basta abrir o spacedesk de novo. Enquanto a opção estiver
ativa, o aparelho não mostra os arquivos no computador; desligue-a para copiar arquivos.

### Sem o app spacedesk (navegador)

No navegador do aparelho, abra `http://ENDEREÇO-DO-PC:28252` (o endereço aparece na
aba Início) e toque em **Conectar**.

### Idioma

O ExtraScreen segue o idioma do sistema (português, inglês, espanhol ou chinês simplificado). Para
escolher outro, vá em **Opções → Idioma**. A troca é imediata.

## 4. Tela adicional ou espelho

Em **Opções → Tela → Modo**:

* **Automático** — cria uma tela adicional quando possível; senão, espelha.
* **Estender** — o aparelho vira um monitor a mais. Ele aparece em
  *Configurações → Telas* do Ubuntu e você pode arrastar janelas para ele.
* **Espelhar** — o aparelho mostra o mesmo conteúdo de um monitor do computador
  (escolha qual em "Monitor espelhado").

Como a tela adicional é criada:

| Sessão | Como | Requisitos |
|---|---|---|
| Wayland (padrão do Ubuntu) | monitor virtual do próprio GNOME | nenhum |
| X11 ("Ubuntu em Xorg") | usa uma saída de vídeo livre da placa (HDMI/DisplayPort sem cabo) | placa com saída livre; autorização automática via polkit |

A posição da tela adicional (direita, esquerda, acima, abaixo) é escolhida em
**Opções → Posição** e pode ser ajustada depois em *Configurações → Telas*.

### Trocar do X11 para o Wayland

No X11 a tela adicional usa uma saída de vídeo da placa. Se houver um monitor físico
ligado na mesma placa (por exemplo, pela porta USB-C), criar a tela adicional pode
deixar esse monitor sem sinal — nesse caso o ExtraScreen espelha em vez de estender. No
Wayland o GNOME cria o monitor virtual por software, sem ocupar saída da placa.

1. Salve seu trabalho e encerre a sessão (menu do canto superior direito → botão de
   desligar → **Encerrar sessão**).
2. Na tela de entrada, clique no seu nome e, **antes de digitar a senha**, clique na
   engrenagem no canto inferior direito.
3. Escolha **Ubuntu** (Wayland). "Ubuntu em Xorg" é o X11.
4. Digite a senha. A escolha fica salva para as próximas entradas.
5. Para conferir: Configurações → Sistema → Sobre → *Sistema de janelas: Wayland*
   (ou, no terminal, `echo $XDG_SESSION_TYPE`).

No Wayland, enquanto um aparelho estiver conectado, o GNOME pode mostrar um ícone de
compartilhamento de tela na barra superior: é normal. Para desconectar, use o app do
aparelho. Se a conexão cair, as janelas que estavam na tela do aparelho voltam para a
tela principal e a tela do aparelho é criada de novo quando ele reconectar.

Para voltar ao X11, repita e escolha "Ubuntu em Xorg". Se a engrenagem não aparecer, o
Wayland está desativado neste computador.

## 5. Qualidade e desempenho

Em **Opções → Imagem**:

* **Resolução**: *Automática* usa a resolução do aparelho. Os perfis **720p (HD)**,
  **1080p (Full HD)**, **1440p (QHD/2K)** e **2160p (4K)** fixam a altura da imagem e
  mantêm o formato da tela do aparelho (ex.: iPhone em 1080p = 2336×1080). Abaixo da
  resolução do aparelho economiza rede; acima dela, no modo Estender, dá mais área de
  trabalho (letras menores) e usa mais rede.
* **Quadros por segundo**: 60 é o mais fluido; 30 economiza bateria e rede.
* **Qualidade**: maior = imagem mais nítida e mais dados.
* **Codificador**: "Placa de vídeo" usa aceleração por hardware (VA-API); "Processador"
  usa o x264.

## 6. Toque, caneta e teclado

Com **Usar toque e teclado do aparelho** ligado, o toque funciona como mouse e o cursor
aparece no aparelho onde o dedo encosta (X11 e Wayland):

* tocar = clique; dois toques rápidos = clique duplo;
* encostar e arrastar = arrastar (selecionar texto, mover janelas);
* segurar parado por ~0,6 s = clique direito (menu de contexto);
* dois dedos = rolar (o conteúdo acompanha os dedos);
* o teclado do app spacedesk digita no computador.

Em Opções → **Toque do aparelho** dá para escolher **Toque nativo** (só no Wayland): o
GNOME recebe toques de verdade (gestos do GNOME, rolagem com um dedo nos apps), mas o
cursor não aparece.

## 7. Segurança

* O servidor só aceita aparelhos de **redes locais** (endereços privados).
* Cada aparelho novo precisa ser **aprovado** no computador. A lista de aparelhos
  permitidos fica em **Opções → Dispositivos permitidos** (o ícone de lixeira remove).
* Para aceitar qualquer aparelho da rede sem perguntar, mude "Novos dispositivos"
  (não recomendado em redes públicas).
* O vídeo trafega sem criptografia na rede local, como no spacedesk sem senha. Evite
  usar em redes públicas.

## 8. Firewall

A instalação já libera a porta para redes locais quando o ufw está ligado. Se você
ligar o ufw depois de instalar, clique em **Opções → Liberar no firewall**. Isso libera a porta 28252 (TCP e UDP) **apenas para a rede local**.
Manualmente:

```bash
sudo ufw allow from 192.168.0.0/24 to any port 28252 proto tcp
sudo ufw allow from 192.168.0.0/24 to any port 28252 proto udp
```

## 9. Iniciar automaticamente

Ligue **Opções → Ligar o servidor ao entrar na sessão**. O servidor roda em segundo
plano (serviço `extrascreen.service` do usuário) mesmo com a janela fechada.

## 10. Solução de problemas

| Problema | O que fazer |
|---|---|
| O computador não aparece no app | Mesma rede? Rede de visitantes costuma isolar aparelhos. Libere o firewall. Adicione o IP manualmente no app. |
| O Android não abre a sessão pelo cabo | Desbloqueie a tela e religue o cabo. Veja a linha **Cabo USB (Android)** na aba Início. Desative a ancoragem USB. Se `lsusb` não mostra o aparelho, o cabo é só de carga. |
| A tela do app fica preta depois de permitir o acesso USB | Falha do próprio app no primeiro pedido. Feche o spacedesk e abra de novo, com o cabo ligado. |
| Conecta e cai | Veja a aba **Ajuda → Mensagens recentes**. Reduza resolução/quadros. |
| Imagem atrasada ou travando | Resolução 720p ou 1080p, 30 quadros por segundo, Wi-Fi de 5 GHz ou cabo USB. Instale os codecs H.264 se aparecer o aviso. |
| "Tela estendida indisponível" no X11 | A placa não tem saída livre ou o helper não foi autorizado: use a sessão Wayland ou o modo Espelhar. |
| Porta 28252 em uso | Feche outro ExtraScreen/servidor; ou mude a porta (o app spacedesk só usa 28252, então prefira liberar a porta). |

Comandos úteis no terminal:

```bash
extrascreen-server --self-test        # verifica dependências
extrascreen-server --list-backends    # mostra como a tela pode ser criada nesta sessão
journalctl --user -u extrascreen -f   # log do serviço em segundo plano
```

## 11. Limitações conhecidas

Veja `RELATORIO-COMPATIBILIDADE.md` e `RELATORIO-DESEMPENHO.md`. Resumo:

* sem áudio (o app spacedesk tem canal de áudio separado, não implementado);
* sem criptografia por senha (TLS-PSK do spacedesk);
* pelo cabo USB, o aparelho Android não transfere arquivos ao mesmo tempo;
* no X11, a tela estendida depende de haver uma saída de vídeo livre na placa.
