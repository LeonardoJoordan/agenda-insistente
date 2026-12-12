# Mudanças

## 1.0.0-beta.1 (12/12/2026): primeira versão de testes

- Google Agenda: o programa leva o cliente OAuth do projeto; quem instala só conecta a conta.
  O cliente próprio virou opção avançada.
- A demonstração (`--demo`) tem a própria pasta de configuração e nunca usa a conta Google
  do banco real.
- Registro de funcionamento e captura de erros: `agenda.log`/`agendactl.log`, um relatório
  por erro não tratado e o rastro das quedas nativas (faulthandler), na pasta `logs`.
- Aba "Sobre" nas preferências: versão, licença, componentes de terceiros, privacidade,
  "copiar as informações" e a pasta dos registros.
- Pastas de dados renomeadas de `AgendaPrototipo` para `AgendaInsistente`, com cópia
  automática na primeira abertura.
- Segurança: textos vindos do Google não são interpretados como HTML; pastas de dados só do
  usuário (0700); canal local em `XDG_RUNTIME_DIR`.
- Dicas ao parar o mouse nos ícones; a ✱ acende com o mouse em cima.
- Post-its de dia inteiro começam pela direita, com inclinação e posição próprias.
- Dependência: só o PySide6-Essentials (sem os Addons).
- Pacotes: instalador do Windows (Inno Setup, por usuário) e AppImage do Linux, gerados por
  `build.py` (Nuitka). A linha de comando vai junto: `AgendaInsistente ctl …`
  (`agendactl.cmd` no Windows).
- "Abrir a agenda quando o computador ligar" (Preferências → Lembretes); no Windows, o
  instalador já oferece marcado.
- Ícone do programa (janela, bandeja, instalador).
- `--sair` fecha a agenda aberta (o instalador usa antes de atualizar).
