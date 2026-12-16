# Agenda Insistente

Agenda pessoal para desktop com cara de caderno de papel desenhado à mão, que **aparece
sozinha** quando há o que fazer. Na tela ficam só as folhas: a agenda do dia com espiral, o
calendário do mês e o bilhete das próximas tarefas, sem janela nem barra de título.

![Agenda Insistente](docs/captura.png)

**Versão 1.3.0.** Funciona no Linux (X11; testada no Linux Mint 22.3 com Cinnamon) e no
Windows 11. Wayland não foi testado.

- Tarefas por horário, em linhas de meia hora; eventos longos viram blocos que se arrastam e
  esticam com o mouse.
- Tarefas importantes (✱), repetição (todo dia, dias da semana, todo mês…), pendentes de dias
  anteriores.
- Lembretes: a agenda volta ao primeiro plano em intervalos e antes de cada tarefa, sem
  atrapalhar tela cheia nem os programas que você escolher. Se ficar horas sem ser usada,
  ela aparece "do nada" (até 2 vezes por dia) com um bilhete para você não esquecer que
  tem agenda.
- Google Agenda: as tarefas sincronizam nos dois sentidos (casa, trabalho, celular) e as
  outras agendas da conta aparecem para leitura.
- Linha de comando (`agendactl`) e servidor MCP: tudo o que se faz na tela, uma IA também faz.

## Instalar

- **Windows 10/11:** baixe `AgendaInsistente-<versão>-instalador.exe` na página de
  [versões](https://github.com/LeonardoJoordan/agenda-insistente/releases). Não pede
  administrador. O Windows pode avisar "O Windows protegeu o computador" (o instalador não
  é assinado): "Mais informações" → "Executar assim mesmo".
- **Linux:** baixe `AgendaInsistente-<versão>-x86_64.AppImage`, dê permissão de execução
  (`chmod +x`) e abra. Para abrir junto com o computador: Preferências → Lembretes →
  "Abrir a agenda quando o computador ligar".

Para compilar os pacotes: [docs/COMPILAR.md](docs/COMPILAR.md).

## Como rodar (a partir do código)

Requisitos: Python 3.11 ou mais novo. A versão usada no desenvolvimento é a 3.13, com o
PySide6-Essentials fixado em `requirements.txt`.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt        # Windows: .venv\Scripts\pip install -r requirements.txt
.venv/bin/python main.py                         # Windows: .venv\Scripts\python main.py
```

```bash
python main.py --demo          # banco de demonstração, com tarefas de exemplo (sem o seu Google)
python main.py --version       # versão
python main.py --verbose       # mais detalhes no terminal
python main.py --demo --software   # desenho sem GPU, para comparar
python -m unittest discover -s tests   # testes
```

Onde ficam os dados (só o seu usuário lê):

| | Linux | Windows |
|---|---|---|
| Banco de dados | `~/.local/share/AgendaInsistente/Agenda/` | `%APPDATA%\AgendaInsistente\Agenda\` |
| Registros de erro | `~/.local/share/AgendaInsistente/Agenda/logs/` | `%LOCALAPPDATA%\AgendaInsistente\Agenda\logs\` |
| Google (token) e preferências | `~/.config/AgendaInsistente/` | `%LOCALAPPDATA%\AgendaInsistente\Agenda\` e registro |

Versões de antes da 1.0.0-beta.1 usavam pastas `AgendaPrototipo`. Na primeira abertura, a
agenda fecha a versão antiga, se estiver aberta, e **copia** os dados para as pastas novas.
As antigas ficam como cópia de segurança.

## Como usar

- **Mover:** arraste qualquer área vazia do papel (título, margens, bilhetes).
- **Tamanho:** engrenagem → **Aparência** → "Agenda na tela" (em %), ou arraste o canto dobrado
  do bilhete "Próximas tarefas", ou use Ctrl + / Ctrl − / Ctrl 0.
- **Tamanho da letra:** engrenagem → **Aparência** → "Letra das tarefas" (12 a 24). As linhas
  acompanham a letra: se o horário do dia não couber na folha, a agenda ganha uma barra de
  rolagem (roda do mouse ou arrastar a barra). Quando a agenda aparece, ela rola até a hora
  atual, com o que ainda vem embaixo.
- **Fechar / minimizar:** × e – no canto superior direito da agenda (Ctrl+Q também fecha).
- **Menu:** clique com o botão direito no papel, ou no ícone da bandeja.
- **Escrever:** clique numa linha vazia e digite. Enter ou sair do campo grava; Esc desfaz.
  ↑/↓ andam entre as linhas. Apagar o texto remove a tarefa.
- **Dicas:** pare o mouse sobre um ícone (caixa, ↻, borracha, horário, engrenagem…) e
  uma tirinha de papel explica o que ele faz.
- **Apagar uma tarefa:** passe o mouse e clique na **borracha**, no fim da linha (no bloco,
  no canto de cima), ou tecle Ctrl+Delete na tarefa em edição. Um papelzinho pergunta
  "Apagar esta tarefa?" com o "não" já marcado (Enter sozinho não apaga). Numa tarefa que
  repete, as respostas são "só este dia / este e os próximos / não".
- **Mudar uma tarefa de horário ou de dia:** segure o botão do mouse em cima do texto da
  tarefa e arraste. Dentro da folha, ela muda de horário (a tarefa de uma linha anda de
  linha em linha; o bloco, de 5 em 5 minutos). Solta num dia do **calendário**, ela sai do
  dia atual e vai para aquele, no mesmo horário. Parar em cima da seta do mês vira o mês.
  Esc desiste. Dias que já passaram não aceitam a tarefa. Numa tarefa que repete, mudar de
  dia vale só para aquela vez. Um clique sem arrastar só seleciona.
- **Ficha da tarefa:** um clique numa tarefa, num bloco ou num evento do Google cola um post-it
  por cima das "Próximas tarefas". Ali se muda o horário (setinhas, roda do mouse ou ↑/↓), a
  data (clique nela: abre o mês), o texto, o **local** e os **detalhes**; embaixo ficam destacar,
  repetir e apagar. Cada campo grava ao sair dele; Esc desfaz. O post-it sai com Esc, com o ×,
  clicando fora ou sozinho, depois de 2 minutos sem uso (Preferências → Agenda: de 30 segundos
  a 10 minutos).
- **Links:** endereços da web (`https://…`, `www.…`, `site.com.br`) no texto, no local ou nos
  detalhes ficam sublinhados; um clique abre o navegador. No campo em edição, Ctrl+clique.
- **Botão direito** numa tarefa: as mesmas ações, cada uma com o seu símbolo, num menu ao lado do mouse.
- **Selecionar e editar:** um clique seleciona a tarefa (cantinhos azuis em volta) e abre a
  ficha; dois cliques editam o texto na própria linha. Com ela selecionada: Enter ou F2 edita,
  Delete apaga (com a pergunta), Ctrl+D conclui, Ctrl+I destaca e Esc solta.
- **Eventos longos com o mouse:** puxe a tarefa pela borda de baixo (estende o fim) ou pela
  de cima (estende o início), onde o cursor vira ↕: ela vira um bloco. No bloco é igual: a
  borda de cima muda o início e a de baixo, o fim; pelo meio, o arrasto move a tarefa inteira. Tudo anda de 5 em 5 minutos; encolher até 30 minutos
  devolve a tarefa à linha.
- **Outra tarefa no horário de um bloco:** clique no "+" ao lado do bloco, junto da hora.
  O bloco vai para a metade direita e as linhas dele ficam livres à esquerda. Clicar fora
  delas sem escrever nada devolve o bloco ao lugar.
- **Várias coisas no mesmo horário:** dividem a linha em colunas iguais (até 4), tarefas e
  blocos. A tarefa mais cedo fica à esquerda e as outras seguem pelo horário; os blocos vêm
  depois das tarefas. Texto que não cabe termina em "…"; a ficha mostra inteiro.
- **Outra tarefa no mesmo horário de uma tarefa:** clique no "+" na frente da caixa dela.
  A linha ganha mais uma coluna vazia; clicar fora sem escrever desfaz.
- **Horário do dia:** cada página é o dia do calendário (00:00 a 24:00). A folha mostra
  só a faixa escolhida em engrenagem → **Agenda** (padrão das 06 às 24; pelo menos 6 horas).
  O que estiver marcado fora da faixa aparece na primeira ou na última linha, com o horário
  em **marca-texto vermelho**. Uma tarefa não passa da meia-noite.
- **Linhas por hora:** 1, 2 (uma por meia hora), 3 (20 min) ou 4 (15 min). Qualquer horário
  continua valendo em todas; se as linhas não couberem na folha, a agenda rola.
- **Linha da hora atual:** uma pincelada vermelha, bem clara, anda com o relógio por baixo das
  linhas e do texto: o que está acima dela já passou. Só aparece no dia de hoje.
- **Preferências:** a engrenagem vira a página numa pasta com abas: **Aparência**
  (tamanho, letra, marca-texto), **Agenda** (horário do dia, linhas por hora, bilhete "Próximas tarefas"),
  **Lembretes** e **Sincronização** (Google Agenda). Ctrl+Tab troca de aba.
- **Pendentes:** tarefas não concluídas de dias anteriores (eventos longos também)
  aparecem num marcador vermelho no topo da folha ("3 pendentes"), que treme a cada 6,5 s
  enquanto houver pendências (para com o mouse em cima). Clique nele: o post-it
  lista as pendentes por dia. A caixa conclui; com o mouse em cima, o relógio reagenda
  (outro dia e horário, já com o horário original; evento longo com início e fim) e o × exclui. "concluir todas" e "todas para hoje" pedem um segundo
  clique para confirmar. No calendário, os dias com pendência têm um ponto vermelho.
- **Mudar o horário:** clique no horário na frente da tarefa (ou no horário do bloco). Ele
  abre grande, no lugar, com o resto esmaecido. Ajuste hora e minutos com as setinhas, a roda
  do mouse ou ↑/↓; para baixo é mais tarde, como na página (←/→ trocam entre hora e minutos). Tarefa de uma linha mostra só o início.
  Num bloco, mudar o início move o bloco; mudar o fim estica ou encolhe. Enter ou clicar fora grava; Esc cancela.
- **Texto cortado:** quando não cabe na linha, termina em "…". O texto inteiro está na ficha.
- **Horário pelo teclado:** cada linha vale meia hora. Comece o texto com um horário
  para escolher a hora exata ou a duração, em qualquer linha:
  `7:15 Remédio`, `7h30 Café`, `13:00-14:30 Reunião`, `13-14 Almoço`.
  Até 30 minutos, a tarefa fica na linha (com o horário na frente se não for hora cheia
  ou meia hora). Mais que isso vira um bloco desenhado do minuto do início ao do fim.
  Num bloco, digitar só o horário (`15:00 Reunião`) move o bloco e mantém a duração.
  Um horário sozinho precisa de `:` ou `h` (para `2 pães` não virar 02:00). Cuidado:
  `10-12 páginas` no começo do texto vira 10:00–12:00.
- **Repetir:** clique na tarefa e, na ficha, em "repetir" (ou use o botão direito). No post-it,
  escolha todo dia, a cada N dias, dias da semana, todo mês no dia X ou todo ano, e quando
  termina (nunca, depois de N vezes ou numa data). A agenda calcula os dias sozinha; a
  tarefa que repete fica com o ↻ à vista. Para mudar uma delas na folha (texto, horário, destaque,
  arrastar, esticar), a agenda pergunta antes: **só este dia** ou **este e os próximos**
  (←/→ e Enter, ou 1 e 2; Esc desiste); na ficha, a escolha fica no alto. Concluir vale só para o dia. Cada dia perdido conta
  como pendente. Nas "Próximas tarefas" aparece só a próxima vez de cada uma. No "repete" de uma
  tarefa que já repete, a regra nova vale a partir daquele dia; "não repetir mais" para dali
  em diante e deixa aquele dia como tarefa avulsa.
- **Concluir:** clique na caixa, ou Ctrl+D.
- **Importante:** "destacar" na ficha ou no botão direito, ou Ctrl+I. O título (no bloco e na
  ficha, também a borda) ganha marca-texto.
  Tarefas importantes e não concluídas, **a partir de amanhã**, aparecem em "Próximas tarefas".
- **Navegar:** setas ao lado da data (ou Alt+← / Alt+→), clique num dia do calendário,
  Alt+Home volta para hoje. Clicar numa "próxima tarefa" abre o dia dela.

## Google Agenda

Com o Google Agenda conectado, **as tarefas sincronizam nos dois sentidos**: a mesma agenda
em casa, no trabalho e no celular. As outras agendas da conta (a principal, trabalho,
feriados…) aparecem **só para leitura**.

### As tarefas (mão dupla)

- Ficam numa agenda própria no Google, **"Agenda Insistente"**, criada pelo app na
  primeira conexão. Não apague nem renomeie a marca que está na descrição dela: é por ela
  que o outro computador a encontra.
- O que você faz aqui (criar, mudar texto, horário, local ou detalhes, arrastar, concluir, ✱, apagar,
  repetir) vai para o Google uns 3 segundos depois. O que muda no Google (no celular ou no
  outro computador) chega em até 2 minutos, ou na hora com "sincronizar agora".
- **Importante (✱)** = cor **Banana** (amarelo) no Google; pintar um evento de amarelo no
  celular também o marca como importante. **Concluída** fica num campo que o celular não
  mostra: lá a tarefa concluída continua aparecendo normalmente.
- Evento criado no celular **nessa agenda** vira tarefa completa aqui (caixa, ✱, arrastar,
  pendente). Se não cabe numa tarefa (dia inteiro, ou passa da meia-noite), aparece como
  os eventos das outras agendas, só leitura.
- **Repetições** viram repetições do Google (RRULE): no celular aparecem como "toda
  segunda" etc. Uma repetição criada no celular que a agenda não sabe fazer ("2ª segunda do
  mês") aparece certinha, dá para concluir e mudar cada dia, mas a regra só muda no Google.
- **Conflito** (os dois lados mudaram a mesma tarefa antes de sincronizar): vale a mudança
  mais recente.
- **Sem internet:** as mudanças esperam e vão quando a conexão voltar.
- **Primeira conexão:** vão para o Google as tarefas **de hoje em diante e as pendentes**;
  as avulsas já concluídas de dias passados ficam só neste computador. Antes, a agenda guarda
  uma cópia do banco ao lado dele (`agenda-antes-do-google-AAAAMMDD-HHMMSS.db`).
- **Segundo computador:** conecte com a **mesma conta** e o **mesmo arquivo do cliente**
  (o JSON do Google Cloud; a permissão de mexer na agenda própria vale só para o cliente
  que a criou). Ele traz o que está no Google. Se este computador já tinha tarefas
  próprias, a agenda pergunta: **juntar com o Google** ou **usar só o que está no Google**
  (as daqui são apagadas).
- Quem conectou antes desta versão precisa **conectar de novo**: a autorização antiga era
  só de leitura. A página do Google Agenda avisa.

### As outras agendas (só leitura)

O que vem delas só se lê aqui. Para mudar um evento, mude no Google; a agenda busca de novo
a cada 15 minutos (ou em "sincronizar agora").

- **Com horário:** entram na página como as tarefas, com um **ponto na cor da agenda** no
  lugar da caixa. Não dá para arrastar, esticar, concluir nem marcar ✱. Clicar abre um
  post-it com quando acontece, de qual agenda e o local.
- **Fora da faixa do dia** (ex.: 03:00 com a página das 06 às 24): aparece na primeira
  (ou na última) linha com o horário real em **marca-texto vermelho**, para avisar que não
  está no lugar. Evento que passa da meia-noite aparece nos dois dias, cortado, também com o
  horário em vermelho.
- **Dia inteiro e vários dias:** viram post-its pequenos colados no alto da folha, de cada
  lado da frase do dia, na cor da agenda (feriado em verde-água). Cabem 4; com mais, o
  último vira "+N", que abre a lista do dia. Evento de vários dias mostra "até DD/MM".
- **Feriados:** com a agenda "Feriados no Brasil" marcada (adicione no Google em "Outras
  agendas → + → Agendas de interesse"), os feriados ganham no calendário o mesmo rabisco do
  fim de semana. As datas comemorativas (Dia das Mães, Dia dos Namorados…) não: aparecem
  só como post-it no dia, e nunca nas "Próximas tarefas".
- **Horários sempre em Brasília**, qualquer que seja o fuso do evento.
- **Repetições** vêm já calculadas pelo Google: entra qualquer regra.
- Eventos dessas agendas **não viram pendentes** e só aparecem nas "Próximas tarefas" no
  modo "todas", e só das agendas marcadas "nas próximas" (na página do Google Agenda). O
  aviso antes de cada tarefa vale também para eles.
- **Próximas tarefas: até N dias** (preferências; padrão 30 dias). Um bilhete sempre cheio
  de coisa distante acaba sendo ignorado; o prazo vale para tudo o que aparece ali.
- Ficam de fora: eventos cancelados, convites que você recusou e "local de trabalho".

### Como ligar

1. Engrenagem → aba **Sincronização** → **conectar**. O navegador abre; escolha a conta.
2. Enquanto o Google não terminar a verificação do app, ele mostra o aviso **"O Google não
   verificou este app"**: clique em **Avançado → Acessar Agenda Insistente (não seguro)**.
3. Marque as duas permissões: **ler as agendas** (`calendar.readonly`) e **criar e gerenciar
   só as agendas que o próprio app criou** (`calendar.app.created`). A agenda não pede para
   mexer nas suas outras agendas.
4. Escolha quais outras agendas aparecem (a principal já vem marcada).
5. No outro computador, conecte a mesma conta.

O acesso usa o cliente OAuth que vai junto com o programa. Quem preferir usar o próprio
cliente do Google Cloud (tipo "App para computador") pode instalá-lo em "avançado: usar um
cliente OAuth próprio…", na mesma aba, ou com `agendactl google-cliente ARQUIVO.json`.

O token fica na pasta de configuração (`google_token.json`), legível só pelo seu usuário.
"Desconectar" revoga a autorização no Google, apaga o token e tira os eventos das outras
agendas. As tarefas ficam aqui, mas param de ir para o Google; conectar de novo à mesma conta
continua de onde parou.

Pela linha de comando:

```bash
./agendactl google                          # estado, conta, mão dupla, agendas
./agendactl google-cliente ARQUIVO.json     # usa um cliente OAuth próprio (opcional)
./agendactl google-conectar [--dados juntar|descartar]   # abre o navegador e sincroniza
./agendactl google-escolher Trabalho Família [--modo add|remove]
./agendactl google-proximas Feriados --modo remove   # agenda fora das Próximas tarefas
./agendactl google-sincronizar [--dados juntar|descartar]
./agendactl google-desconectar
```

A linha de comando e o app não sincronizam ao mesmo tempo (trava de arquivo); um espera o
outro. Pelo MCP, uma IA grava tarefas normalmente (elas sincronizam), vê os eventos das
outras agendas (`source: "google"`, ids `g:…`, só leitura) e pode ver o estado, escolher
agendas e sincronizar. Conectar, desconectar e instalar o cliente ficam só no terminal.

## Linha de comando e MCP (para você e para uma IA)

Tudo o que se faz na tela também pode ser feito por `agendactl` (ou `agendactl.cmd` no
Windows), que fica na pasta do projeto e usa o Python do `.venv`. A mesma lista de comandos
vira as ferramentas do servidor MCP, para uma IA (Claude Code, Claude Desktop…) usar a agenda.

```bash
./agendactl -h                              # lista dos comandos
./agendactl dia amanhã                      # tarefas do dia, com a frase
./agendactl nova "13:00-14:30 Reunião" --data sexta --importante
./agendactl editar 3f2a --inicio 15:00      # id (ou os 4+ primeiros caracteres)
./agendactl reagendar 3f2a --data +7        # mesmo que "editar"
./agendactl concluir 3f2a | apagar 3f2a | restaurar 3f2a
./agendactl repetir 3f2a semanal --dias seg,qua --vezes 10   # diario [--cada 15] | mensal [--dia 10] | anual | nao
./agendactl editar 9c1e@sexta --inicio 09:00 --escopo proximos   # dia de uma série: <série>@<data>
./agendactl pendentes | concluir-pendentes | pendentes-para-hoje
./agendactl proximas | buscar medico | mes 2027-01
./agendactl prefs | pref nagIntervalMin 120 | programas | prioridade firefox
./agendactl status | mostrar 20/12 | esconder | encerrar | janela --escala 0.8 --por-cima sim
./agendactl --json proximas                 # saída em JSON; erros também (código de saída 1)
./agendactl --db outro.db ... | --demo ...  # outro banco
```

Datas aceitas: `AAAA-MM-DD`, `DD/MM[/AAAA]`, hoje, amanhã, ontem, depois de amanhã,
anteontem, `+N`/`-N` e dias da semana ("sexta" = a próxima, ou hoje se hoje for sexta).
Horários: `7`, `7:15`, `7h15`, de 00:00 a 23:59; como fim, `24` (ou `00:00`) é a meia-noite.

**Com o app aberto**, a linha de comando avisa o app depois de cada gravação, e a tela
se atualiza na hora. Gravações feitas por outros meios (outro programa no mesmo banco,
edição do `Agenda.conf`) aparecem em até 3 s. `mostrar`, `esconder`, `encerrar`, `janela`
e `status` falam com o app por um canal local (QLocalServer, um por banco e por usuário).
Abrir o app uma segunda vez só traz o que já está aberto para a frente.

**MCP** (servidor por stdio, sem dependências; protocolo 2025-06-18, aceita os anteriores):

```bash
claude mcp add agenda -- /caminho/para/agenda-prototipo/agendactl mcp
```

No Claude Desktop ou em outro cliente, o comando é `agendactl mcp` (Windows: `agendactl.cmd mcp`).
Na versão instalada, o próprio programa faz o papel do `agendactl`: `AgendaInsistente ctl …`
(AppImage: `./AgendaInsistente-….AppImage ctl …`; Windows: `agendactl.cmd` na pasta do
programa). Para o MCP, o comando é o executável com os argumentos `ctl mcp`.
As ferramentas marcam o que só lê e o que apaga (`readOnlyHint`/`destructiveHint`), e
`--db`/`--demo` funcionam antes de `mcp`.

## Estrutura

```
main.py                    inicialização, flags de teste
agenda/data.py             SQLite: schema versionado, repositório, dados de exemplo
agenda/layout.py           onde cada tarefa/bloco aparece na página; atalho "13:00-14:30 texto"
agenda/service.py          regras sem Qt: criar, mover, concluir, pendentes, busca, datas, séries
agenda/recurrence.py       regras de repetição: em que dias uma série acontece (sem Qt, sem banco)
agenda/gcal.py             Google Agenda: login (loopback + PKCE), API, leitura, lugar na página
agenda/gtwoway.py          mão dupla das tarefas com a agenda própria no Google
agenda/rrule.py            regra de repetição da agenda ↔ RRULE do Google
agenda/gsync.py            Google Agenda na tela: estado, escolha, sincronização periódica
agenda/controller.py       estado da interface (dia, calendário, próximas); grava pelo service
agenda/commands.py         catálogo de comandos: vira a linha de comando e as ferramentas MCP
agenda/cli.py              agendactl (argparse gerado do catálogo)
agenda/mcp_server.py       servidor MCP (JSON-RPC por stdio)
agenda/ipc.py, watch.py    canal local com o app aberto; recarga de mudanças externas
agenda/shell.py            app flutuante: escala, posição, máscara, menu, bandeja
agenda/autostart.py        abrir com o sistema (Run do Windows, autostart do XDG)
build.py                   compila com o Nuitka e gera o instalador/AppImage (docs/COMPILAR.md)
packaging/                 instalador do Windows (Inno Setup) e AppImage do Linux
assets/icons/              ícone do programa (tools/make_icons.py gera os tamanhos)
agenda/paperkit/ink.py     geometria "à mão" determinística (ruído semeado)
agenda/paperkit/items.py   componentes desenhados: folha, espiral, fita, pauta, caixa, ✱…
agenda/paperkit/theme.py   carregamento do tema e das fontes
theme/default.json         tokens: cores, fontes, traço, sombra, grão, layout
qml/                       composição das telas (DailyPage, CalendarNote, UpcomingNote…)
fonts/                     coloque aqui .ttf/.otf; são carregadas automaticamente
```

Princípios aplicados:

- **Irregularidade estável:** cada elemento tem uma chave de semente (`seedKey`), e o
  ruído depende do comprimento do traço. Nada muda entre repinturas.
- **Escala única:** tudo é desenhado num canvas lógico (1240×1025) e escalado. As
  texturas só são regeneradas quando o redimensionamento para.
- **Tema central:** cores, espessuras, rugosidade, sombra e fontes vêm de `theme/default.json`.
- **Linhas e blocos:** a posição de cada tarefa é calculada em `agenda/layout.py`
  (sem Qt, com testes em `tests/`). O que acontece no mesmo horário divide a
  largura em colunas iguais (até 4; além disso, "+N"). Blocos só ficam lado a lado se os
  horários se cruzam.
- **Dados:** UUID, `updated_at` e exclusão lógica; migrações via `PRAGMA user_version`.

## Limitações conhecidas

- Fontes incluídas em `fonts/` (licença SIL OFL 1.1, do repositório google/fonts):
  Fredericka the Great (títulos grandes), Kalam (títulos médios) e Patrick Hand (texto e
  números). Todas cobrem os acentos do português.
  O ✱ vem de uma fonte do sistema.
- O grão do papel é procedural e provisório.
- Mais de 4 coisas no mesmo horário: as excedentes só aparecem como "+N".
- Não dá para criar um bloco arrastando numa área vazia.
- Ainda não há: notificações, tarefas sem horário, desfazer.
- Repetição: sem "2ª segunda do mês" nem "último dia útil". Uma tarefa diária põe ponto em
  todos os dias do calendário.
- Wayland não foi testado. O Mint usa X11 por padrão.
- Google Agenda: sem Google Tasks. Nas outras agendas, a cor é a da agenda (a cor própria
  de um evento é ignorada) e só se lê; eventos de até 60 dias atrás e 400 dias à frente.
  Na agenda das tarefas, dia inteiro e o que passa da meia-noite ficam só leitura. Cada dia mexido de uma repetição antiga custa
  duas consultas ao Google na primeira conexão.

## Privacidade

As tarefas ficam neste computador. Só com o Google Agenda conectado elas vão para a agenda
"Agenda Insistente" da sua conta; o app não manda dados a nenhum outro lugar e não tem
telemetria. Detalhes em [docs/PRIVACIDADE.md](docs/PRIVACIDADE.md).

## Relatar um problema

Preferências → **Sobre** → "copiar as informações": copia a versão, o sistema e o último
relatório de erro. Cole numa issue do GitHub, junto com o que você estava fazendo. Os
registros ficam na pasta de logs (tabela acima) e não levam títulos de tarefas, tokens nem
e-mail. Problemas de segurança: veja [SECURITY.md](SECURITY.md).

## Licença

Copyright © 2026 Leonardo Joordan Belisário Lima da Silva.

A Agenda Insistente é software livre sob a **GNU General Public License, versão 3
exclusivamente** (GPL-3.0-only); veja [LICENSE](LICENSE) e [NOTICE](NOTICE). Componentes de
terceiros (Qt/PySide6 sob LGPL v3, Python, fontes sob SIL OFL 1.1) mantêm as suas licenças:
[docs/THIRD_PARTY_LICENSES.md](docs/THIRD_PARTY_LICENSES.md).
