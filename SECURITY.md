# Segurança

## Relatar uma falha

Use **[Report a vulnerability](https://github.com/GleisonAF/extrascreen/security/advisories/new)**,
na aba *Security*. O relato fica privado. Não abra uma issue pública antes da correção. Só a
versão mais recente recebe correções.

## O que esperar do programa

- **O vídeo e os toques trafegam sem criptografia.** Use em redes de confiança.
- O servidor só aceita redes locais e o cabo USB, e pede aprovação para cada aparelho novo.
  A identificação é informada pelo próprio aparelho: ela evita conexões acidentais, mas
  não é autenticação forte.
- Um aparelho conectado vê a tela e pode controlar o mouse e o teclado.
- Os componentes em `helper/` rodam como root via polkit, para ligar saídas de vídeo, ajustar o
  firewall e instalar codecs ou atualizações.
