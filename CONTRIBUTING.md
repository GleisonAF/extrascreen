# Como contribuir

Relatos de teste, correções e melhorias na documentação são bem-vindos, em português ou inglês.

## Relatar um problema

Abra uma [issue](https://github.com/GleisonAF/extrascreen/issues/new/choose) com a versão do
ExtraScreen, o sistema, a sessão (Wayland ou X11), o aparelho e o tipo de conexão. Estes comandos
ajudam no diagnóstico:

```bash
extrascreen-server --self-test
extrascreen-server --list-backends
journalctl --user -u extrascreen -n 100
```

O log pode mostrar o nome do computador e dos aparelhos e endereços da rede local. Revise antes
de publicar. Falhas de segurança seguem o [SECURITY.md](SECURITY.md).

## Enviar código

1. Faça um *fork* e crie um branch a partir de `main`.
2. Instale as dependências com `sudo scripts/install-deps.sh`.
3. Faça a mudança e inclua um teste quando corrigir um erro.
4. Rode `scripts/test.sh`.
5. Abra o *pull request* explicando o problema, a solução e o que foi testado em aparelho real.

Leia a [arquitetura](docs/ARQUITETURA.md) antes de mudanças grandes. O código e os comentários
são em português.

## Traduções

Os textos ficam em português no código, e as traduções em `src/extrascreen/locale/<idioma>.json`, no
formato `"texto em português": "tradução"`. As atuais ainda não foram revisadas por falantes
nativos, então correções ajudam muito.

- **Corrigir:** edite o arquivo do idioma e mantenha os campos (`{nome}`, `%s`) e as marcas
  (`<b>`) do original.
- **Adicionar um idioma:** copie `en.json`, traduza e inclua o idioma em `LANGUAGES`, em
  `src/extrascreen/i18n.py`. A página web tem a própria tabela, em `src/extrascreen/web/index.html`.
- **Texto novo no código:** use `tr("...")` e inclua a tradução nos arquivos.

Confira com `scripts/check-translations.py`.

*In English: fix or add translations in `src/extrascreen/locale/`, keep the placeholders and tags, and
run `scripts/check-translations.py`.*

## Arquivos do spacedesk

Não envie APK, instaladores, código descompilado, imagens ou qualquer outro arquivo do
spacedesk. Descreva o comportamento observado com suas próprias palavras.

As contribuições são publicadas sob a [licença MIT](LICENSE).
