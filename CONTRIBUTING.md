# Como contribuir

Relatos de teste, correções e melhorias na documentação são bem-vindos, em português ou inglês.

## Relatar um problema

Abra uma [issue](https://github.com/GleisonAF/telaextra/issues/new/choose) com a versão do
TelaExtra, o sistema, a sessão (Wayland ou X11), o aparelho e o tipo de conexão. Estes comandos
ajudam no diagnóstico:

```bash
telaextra-server --self-test
telaextra-server --list-backends
journalctl --user -u telaextra -n 100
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

## Arquivos do spacedesk

Não envie APK, instaladores, código descompilado, imagens ou qualquer outro arquivo do
spacedesk. Descreva o comportamento observado com suas próprias palavras.

As contribuições são publicadas sob a [licença MIT](LICENSE).
