<div align="center">

<img src="data/icons/br.extrascreen.ExtraScreen.svg" width="112" alt="Ícone do ExtraScreen">

# ExtraScreen

**Use um celular ou tablet como segunda tela do seu Linux.**

[![Testes](https://github.com/GleisonAF/extrascreen/actions/workflows/ci.yml/badge.svg)](https://github.com/GleisonAF/extrascreen/actions/workflows/ci.yml)
[![Versão](https://img.shields.io/github/v/release/GleisonAF/extrascreen?label=vers%C3%A3o)](https://github.com/GleisonAF/extrascreen/releases/latest)
[![Licença MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-blue)](LICENSE)

**Português** · [English](README.en.md) · [Español](README.es.md) · [简体中文](README.zh-CN.md)

</div>

O spacedesk transforma um aparelho em monitor, mas o servidor dele é feito para Windows. O
ExtraScreen é um servidor independente para Linux que conversa com os **apps oficiais do
spacedesk** para Android e iPhone/iPad.

> O ExtraScreen se chamava **TelaExtra** até a versão 0.2.0. Veja no [manual](docs/MANUAL.pt-BR.md#vindo-do-telaextra) como atualizar.

<div align="center">
<img src="docs/imagens/inicio-pt_BR.png" width="48%" alt="Aba Início, com o servidor ligado e um tablet conectado pelo cabo USB">
<img src="docs/imagens/opcoes-pt_BR.png" width="48%" alt="Aba Opções, com a comparação dos perfis de imagem">
<br><sub>Interface real, com dados de exemplo.</sub>
</div>

## Recursos

- **Estender ou espelhar** a área de trabalho.
- **Wi-Fi ou cabo USB.** O Android conecta pelo cabo sem rede; o iPhone, pelo Acesso Pessoal.
- **Toque como mouse**: clique, arrasto, clique direito e rolagem com dois dedos.
- **Vídeo H.264**, por hardware (VA-API) ou software (x264), ou JPEG.
- **Aprovação de cada aparelho novo** e acesso restrito a redes locais.
- **Interface em português, inglês, espanhol e chinês simplificado.** Segue o idioma do sistema e
  pode ser trocada em Opções.

## Instalação

Requer **Ubuntu 24.04** (ou derivado) com **GNOME**, em Wayland ou X11.

1. Baixe o arquivo `.deb` da [versão mais recente](https://github.com/GleisonAF/extrascreen/releases/latest).
2. Dê dois cliques nele e escolha **Instalar**, ou use o terminal, na pasta do arquivo:

   ```bash
   sudo apt install ./extrascreen_*_all.deb
   ```

3. Instale o app **spacedesk** no aparelho, pela Google Play ou App Store.

## Como usar

**Pela Wi-Fi:** abra o ExtraScreen, abra o spacedesk no aparelho e toque no nome do computador.

**Android pelo cabo USB:** com o ExtraScreen aberto e a tela do aparelho desbloqueada, ligue o
cabo. O Android pergunta se quer abrir o spacedesk; aceite. O app não tem um botão para isso.

**iPhone pelo cabo:** ative o Acesso Pessoal, ligue o cabo e toque no nome do computador.

Na primeira vez, aprove o aparelho no computador. O [manual](docs/MANUAL.pt-BR.md)
traz as opções e a solução de problemas.

> [!NOTE]
> Com **Conectar Android pelo cabo USB** ligado, o Android não mostra os arquivos no
> computador. Desligue essa opção para copiar arquivos.

## Compatibilidade

| Cenário | Situação |
|---|---|
| Android por Wi-Fi e por cabo USB | Testado em um Galaxy Tab A9+, com vídeo JPEG |
| iPhone por Wi-Fi e por cabo | Testado, com H.264 e JPEG |
| Tela adicional no Wayland (GNOME) | Testado |
| Tela adicional no X11 | Testado; exige uma saída de vídeo livre na placa |
| Navegador, sem app | Experimental |
| Outras distribuições e ambientes gráficos | Não testado |

**Limitações:** não há áudio e o vídeo **não é criptografado**, então evite redes públicas.
Veja o [relatório completo](docs/RELATORIO-COMPATIBILIDADE.md) e o que
[ainda falta testar](docs/TESTES.md#3-ainda-não-testado).

## Desenvolvimento

```bash
git clone https://github.com/GleisonAF/extrascreen.git
cd extrascreen
sudo scripts/install-deps.sh   # dependências
scripts/run-dev.sh             # abre a interface sem instalar
scripts/test.sh                # testes
scripts/build-deb.sh           # gera o pacote em dist/
```

| Pasta | Conteúdo |
|---|---|
| `src/extrascreen/` | servidor, vídeo, telas, entrada e interface |
| `helper/` | componentes com privilégio, chamados via polkit |
| `data/` | atalho, ícones, serviço, regras udev e polkit |
| `packaging/` | metadados do pacote Debian |
| `tests/` | testes e cliente simulado |
| `docs/` | documentação |

## Documentação

- [Manual do usuário](docs/MANUAL.pt-BR.md)
- [Arquitetura](docs/ARQUITETURA.md)
- [Especificação do protocolo](docs/PROTOCOLO.md)
- [Compatibilidade](docs/RELATORIO-COMPATIBILIDADE.md) e [desempenho](docs/RELATORIO-DESEMPENHO.md)
- [Registro de testes](docs/TESTES.md)
- [Histórico de mudanças](CHANGELOG.md)

## Aviso

Projeto pessoal e independente, sem vínculo com a datronicsoft nem com qualquer outra empresa
ou instituição. "spacedesk" é marca da datronicsoft, citada só para indicar compatibilidade.
O protocolo foi estudado para fins de interoperabilidade, e este repositório não contém
código, binários ou recursos do spacedesk.

## Licença

[MIT](LICENSE) © 2026 [GleisonAF](https://github.com/GleisonAF)
