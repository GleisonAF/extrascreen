# Histórico de mudanças

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/).
As versões anteriores à 0.1.15 não foram publicadas; o resumo delas fica aqui como registro.

## [0.3.0] - 2026-12-30

### Alterado
- O programa passa a se chamar **ExtraScreen**; até a 0.2.0, o nome era TelaExtra. Mudam também o
  pacote (`extrascreen`), os comandos (`extrascreen`, `extrascreen-server`), o serviço
  (`extrascreen.service`) e o endereço do repositório.
- O pacote novo substitui o antigo. Na primeira abertura, o ExtraScreen traz a configuração, os
  aparelhos permitidos e o início automático, e encerra o serviço antigo.

**Para atualizar a partir do TelaExtra**, feche o programa e instale pelo terminal
(`sudo apt install ./extrascreen_0.3.0_all.deb`). O botão "Instalar atualização…" do TelaExtra só
aceita pacotes com o nome antigo.

## [0.2.0] - 2026-12-30

### Adicionado
- Interface em inglês, espanhol e chinês simplificado, além do português. O idioma segue o do
  sistema e pode ser trocado em Opções, sem reiniciar.
- Página web, atalho do menu, avisos e pedidos de senha nos quatro idiomas.
- README e manual em inglês, espanhol e chinês simplificado.

### Corrigido
- Abrir um segundo TelaExtra não remove mais a tela estendida de um que está em uso (X11).

## [0.1.15] - 2026-12-30

Primeira versão pública.

### Alterado
- A atualização pela aba Ajuda abre na pasta de downloads.
- O pacote aponta para a página do projeto.
- Documentação revisada para publicação.

## 0.1.14 - 2026-12-30

### Corrigido
- Android pelo cabo USB: versão do acessório enviada como `1.0`, para o app abrir sozinho.

## 0.1.13 - 2026-12-30

### Adicionado
- Conexão do Android pelo cabo USB (Android Open Accessory), sem rede.
- Situação do cabo na aba Início e chave "Conectar Android pelo cabo USB".

## 0.1.12 - 2026-10-19

### Alterado
- No Wayland o toque funciona como mouse, com o cursor visível e gestos de clique direito e
  rolagem. O toque nativo virou opção.

## 0.1.11 - 2026-10-19

### Corrigido
- Toque no Wayland e ciclo de reconexões quando o GNOME remove o monitor virtual.

## 0.1.10 - 2026-10-19

### Corrigido
- O modo "Estender" passa a espelhar quando não é possível criar a tela adicional.

## 0.1.9 - 2026-10-19

### Corrigido
- No X11, a tela virtual não derruba mais um monitor físico ligado na mesma placa.

## 0.1.8 - 2026-10-19

### Corrigido
- A tela virtual mantém modo e posição quando o conjunto de monitores muda.

## 0.1.5

### Alterado
- Controle de fluxo adaptado ao atraso da rede: cerca de 30 quadros/s também na Wi-Fi.

## 0.1.2

### Corrigido
- Posição da tela estendida e queda do serviço por erro do servidor X.

## 0.1.0 - 2026-10-15

- Primeira versão: servidor compatível com os apps spacedesk, interface GTK 4 e pacote `.deb`.

[0.3.0]: https://github.com/GleisonAF/extrascreen/releases/tag/v0.3.0
[0.2.0]: https://github.com/GleisonAF/extrascreen/releases/tag/v0.2.0
[0.1.15]: https://github.com/GleisonAF/extrascreen/releases/tag/v0.1.15
