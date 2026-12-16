# Mudanças

## 1.3.0 (16/12/2026)

- **Ficha da tarefa:** clicar numa tarefa, num bloco ou num evento do Google cola um post-it
  por cima das "Próximas tarefas", com tudo o que se faz com ela: horário, data (abre o mês),
  texto inteiro, concluir, destacar, repetir e apagar. Sai com Esc, com o ×, clicando fora ou
  sozinho, depois de 2 minutos sem uso (em Preferências → Agenda: 30 s, 1, 2, 5 ou 10 min).
- **Local e detalhes:** dois campos novos em cada tarefa. Vão para o Google Agenda (local e
  descrição), então aparecem nos outros computadores e no celular. Nos eventos das outras
  agendas do Google, a ficha também mostra a descrição.
- **Linhas limpas:** a ✱, a borracha, o ↻, a lupa e a alça "=" saíram das linhas e dos blocos.
  Ficaram a caixa, o horário e o texto; o ↻ é só um sinal nas tarefas que repetem. Destacar
  continua na ficha, no botão direito e no Ctrl+I.
- **Arrastar pelo meio move, pela borda estica**, nas linhas e nos blocos: perto da borda de
  cima ou de baixo o cursor muda, e puxar altera só o início ou só o fim. Uma tarefa de linha
  esticada vira bloco.
- **Tarefa destacada:** a ficha ganha o marca-texto em volta, como os blocos.
- **Botão direito** numa tarefa: um menu com as mesmas ações, cada uma com o seu símbolo,
  ao lado do mouse.
- **Links:** um endereço da web no texto, no local ou nos detalhes aparece sublinhado, e um
  clique abre o navegador (no campo em edição, Ctrl+clique). Com o mouse em cima, a dica diz
  para qual site ele vai. O texto de uma tarefa passou de 120 para até 500 caracteres, para
  um link colado não ficar cortado.
- **Linha da hora atual:** uma pincelada clara, por baixo da pauta e do texto, mostra em que
  ponto do dia estamos e anda sozinha, de pixel em pixel. Ao abrir a janela, a agenda volta
  para hoje e mostra essa linha perto do alto, com o que ainda vem embaixo.
- **Linhas por hora:** agora de 1 a 4 (uma linha a cada 60, 30, 20 ou 15 minutos).
- Tarefa que repete: na ficha, a escolha "só este dia / este e os próximos" fica no alto e vale
  para tudo o que se muda ali, sem uma pergunta a cada mudança.
- Linha de comando e MCP: `--local` e `--detalhes` em `nova` e `editar`; `ver` mostra os dois.

## 1.2.0 (15/12/2026)

- Arrastar qualquer tarefa, também as de uma linha: apertar no texto (ou no horário) e
  puxar muda o horário. A de linha anda de linha em linha e guarda os minutos (07:15 → 07:45).
- Adiar arrastando: solta num dia do calendário, a tarefa (ou o bloco) vai para aquele dia,
  no mesmo horário. Parar numa seta do calendário vira o mês. Dias que já passaram não
  aceitam. Numa tarefa que repete, só aquela vez muda de dia. Esc no meio desiste.
- Com letra grande, segurar a tarefa perto do alto ou do pé da folha rola a pauta.
- Um clique seleciona a tarefa (ou o bloco); dois cliques editam, com o cursor onde se
  clicou. Antes, um clique só já abria a edição. Selecionada, ela mostra os ícones e obedece
  ao teclado: Enter ou F2 edita, Delete pergunta se apaga, Ctrl+D conclui, Ctrl+I destaca,
  Esc solta. Linha vazia: um clique continua bastando para escrever.

## 1.1.0 (13/12/2026)

- Tamanho da letra das tarefas em Preferências → Aparência (12 a 24). As linhas acompanham
  a letra; se o horário do dia não couber na folha, a agenda ganha barra de rolagem (roda do
  mouse ou arrastar a barra).
- Quando a agenda aparece, ela rola até a hora atual, deixando à vista o que ainda vem.
- O tamanho da agenda na tela saiu do menu da bandeja e foi para Preferências → Aparência.
  Ao mudar o tamanho (ou com Ctrl + e Ctrl −), a agenda cresce em volta do mouse: as setas
  ‹ › ficam embaixo dele, sem precisar reposicionar a cada clique.
- "Linhas por hora: automático" saiu: com a rolagem, a agenda usa sempre 2 linhas por hora,
  a não ser que você escolha 1.
- Cutucadas: se a agenda passa 4 h sem aparecer nem ser usada, ela aparece "do nada" com
  um post-it amarelo e uma frase curta (50 frases, que se revezam); sem uso, outra 6 h
  depois. No máximo 2 por dia, só dentro do horário do dia, nunca com tela cheia ou programa
  com prioridade. "anotar agora" leva à linha da hora atual de hoje.
- Escolher "Mostrar a agenda a cada → nunca" ou desmarcar "Ligar os lembretes" abre um
  post-it que pergunta se é isso mesmo, com uma birra diferente a cada vez (12). Respostas:
  sim, não (vem marcado) e, na versão instalada, desinstalar (Windows: abre o
  desinstalador; AppImage: apaga o arquivo, os dados ficam).
- "Nunca" agora quer dizer: sem aparecer a cada X horas e sem cutucadas. O aviso antes de
  cada tarefa continua; para desligar tudo, desmarque "Ligar os lembretes".
- Não incomodar: um programa com prioridade segura a agenda só enquanto está em uso.
  Minimizou, trocou de janela ou fechou, ela aparece em seguida.
- O bilhete "Próximas tarefas" tem o seletor "todas | importantes" embaixo do título (saiu
  das preferências).
- Os post-its abrem cada vez num lugar e num ângulo um pouco diferentes.
- "Simular uma cutucada" em Preferências → Lembretes.
- Linha de comando e MCP no Windows: entrada e saída sempre em UTF-8 (o MCP caía ao listar
  as ferramentas e gravava acentos errado).
- Testes: `AGENDA_HOME` põe dados, registros e preferências numa pasta só; no Windows os
  testes mexiam nas preferências reais (registro).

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
