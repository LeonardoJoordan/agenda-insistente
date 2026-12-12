# Agenda flutuante — protótipo técnico (PySide6 + Qt Quick)

Objetivo: validar a fundação antes do desenvolvimento definitivo. Este protótipo
ainda **não** é o app final.

## Como rodar

Requisitos: Python 3.11+ e PySide6 6.8+. A versão usada no desenvolvimento está em `requirements.txt`.

Ambiente virtual (uma vez por máquina):

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt        # Windows: .venv\Scripts\pip install -r requirements.txt
source .venv/bin/activate                         # Windows: .venv\Scripts\activate
```

Com o venv ativo, os comandos abaixo usam o Python dele. Sem ativar, use `.venv/bin/python main.py ...`.

```bash
python main.py --demo          # banco de demonstração, com tarefas de exemplo
python main.py                 # banco "real" (~/.local/share/AgendaPrototipo/Agenda/agenda.db)
python main.py --demo --bench  # mostra o tempo até o 1º quadro e a memória
python main.py --demo --software   # sem GPU, para comparar
python main.py --demo --no-mask    # sem máscara de cliques, para comparar
python -m unittest discover -s tests   # todos os testes (posição, regras, linha de comando, MCP)
```

No Windows, use `py main.py --demo`. A escala, a posição e o "sempre no topo"
ficam salvos (QSettings).

## Como usar

- **Mover:** arraste qualquer área vazia do papel (título, margens, bilhetes).
- **Tamanho:** arraste o canto dobrado do bilhete "Próximas tarefas", ou use Ctrl + / Ctrl − / Ctrl 0.
- **Fechar / minimizar:** × e – no canto superior direito da agenda (Ctrl+Q também fecha).
- **Menu:** clique com o botão direito no papel, ou no ícone da bandeja.
- **Escrever:** clique numa linha de hora e digite. Enter ou sair do campo grava; Esc desfaz.
  ↑/↓ andam entre as linhas. Apagar o texto remove a tarefa.
- **Dicas:** pare o mouse sobre um ícone (caixa, ✱, ↻, borracha, horário, engrenagem…) e
  uma tirinha de papel explica o que ele faz.
- **Apagar uma tarefa:** passe o mouse e clique na **borracha**, no fim da linha (no bloco,
  no canto de cima), ou tecle Ctrl+Delete na tarefa em edição. Um papelzinho pergunta
  "Apagar esta tarefa?" com o "não" já marcado (Enter sozinho não apaga). Numa tarefa que
  repete, as respostas são "só este dia / este e os próximos / não".
- **Eventos longos com o mouse:** passe o mouse numa tarefa e puxe a alça "=" (à esquerda
  da ✱) para baixo (estende o fim) ou para cima (estende o início): a tarefa vira um bloco.
  No bloco, a borda de cima muda o início e a de baixo muda o fim; arraste pelo corpo (ou
  pelo horário) para mudar de hora. Tudo anda de 5 em 5 minutos; encolher até 30 minutos
  devolve a tarefa à linha.
- **Outra tarefa no horário de um bloco:** clique no "+" ao lado do bloco, junto da hora.
  O bloco vai para a metade direita e as linhas dele ficam livres à esquerda. Clicar fora
  delas sem escrever nada devolve o bloco ao lugar.
- **Várias coisas no mesmo horário:** dividem a linha em colunas iguais (até 4), tarefas e
  blocos. A tarefa mais cedo fica à esquerda e as outras seguem pelo horário; os blocos vêm
  depois das tarefas. Texto que não cabe termina em "…" com a lupa, que abre o texto inteiro.
- **Outra tarefa no mesmo horário de uma tarefa:** clique no "+" na frente da caixa dela.
  A linha ganha mais uma coluna vazia; clicar fora sem escrever desfaz.
- **Horário do dia:** cada página é o dia do calendário (00:00 a 24:00). A folha mostra
  só a faixa escolhida em engrenagem → **Agenda** (padrão das 06 às 24; pelo menos 6 horas).
  O que estiver marcado fora da faixa aparece na primeira ou na última linha, com o horário
  em **marca-texto vermelho**. Uma tarefa não passa da meia-noite.
- **Linhas por hora:** 2 (uma por meia hora) ou 1. No automático, a agenda usa 1 quando
  as linhas de meia hora ficariam apertadas (faixa longa ou agenda pequena na tela). Com 1
  linha por hora continua dando para marcar qualquer horário ("7h30 Café" vai para a linha
  das 7h, com o horário na frente).
- **Preferências:** a engrenagem vira a página numa pasta com abas: **Aparência**
  (marca-texto), **Agenda** (horário do dia, linhas por hora, bilhete "Próximas tarefas"),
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
- **Texto cortado:** quando não cabe na linha, aparece "…" e uma lupa. A lupa abre um
  post-it com o texto inteiro. Clique no horário de início ou de fim e ajuste hora e
  minutos com as setinhas, a roda do mouse ou ↑/↓. Clique no texto para editá-lo. Enter
  grava, Esc desfaz; clicar fora grava e fecha.
- **Horário pelo teclado:** cada linha vale meia hora. Comece o texto com um horário
  para escolher a hora exata ou a duração, em qualquer linha:
  `7:15 Remédio`, `7h30 Café`, `13:00-14:30 Reunião`, `13-14 Almoço`.
  Até 30 minutos, a tarefa fica na linha (com o horário na frente se não for hora cheia
  ou meia hora). Mais que isso vira um bloco desenhado do minuto do início ao do fim.
  Num bloco, digitar só o horário (`15:00 Reunião`) move o bloco e mantém a duração.
  Um horário sozinho precisa de `:` ou `h` (para `2 pães` não virar 02:00). Cuidado:
  `10-12 páginas` no começo do texto vira 10:00–12:00.
- **Repetir:** passe o mouse na tarefa e clique no ↻ (entre a alça e a ✱). No post-it,
  escolha todo dia, a cada N dias, dias da semana, todo mês no dia X ou todo ano, e quando
  termina (nunca, depois de N vezes ou numa data). A agenda calcula os dias sozinha; a
  tarefa que repete fica com o ↻ sempre à vista. Para editar uma delas (texto, horário, ✱,
  arrastar, esticar), a agenda pergunta antes: **só este dia** ou **este e os próximos**
  (←/→ e Enter, ou 1 e 2; Esc desiste). Concluir vale só para o dia. Cada dia perdido conta
  como pendente. Nas "Próximas tarefas" aparece só a próxima vez de cada uma. No ↻ de uma
  tarefa que já repete, a regra nova vale a partir daquele dia; "não repetir mais" para dali
  em diante e deixa aquele dia como tarefa avulsa.
- **Concluir:** clique na caixa, ou Ctrl+D.
- **Importante:** passe o mouse na linha e clique no ✱ à direita, ou Ctrl+I.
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
- O que você faz aqui (criar, mudar texto ou horário, arrastar, concluir, ✱, apagar,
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

### Como ligar (uma vez)

Cada pessoa cria o seu próprio acesso no Google Cloud. É gratuito, mas são vários passos.
Os nomes dos menus mudam com o tempo; confira na tela.

1. Em <https://console.cloud.google.com>, crie um projeto (por exemplo, "Agenda").
2. Em **APIs e serviços → Biblioteca**, procure **Google Calendar API** e ative.
3. Em **Google Auth Platform** (antiga "Tela de consentimento OAuth"), configure o app:
   nome, e-mail de suporte e público **Externo**.
4. Em **Público-alvo**, clique em **Publicar app** para passar de "Teste" para
   **Produção**. Em "Teste", a autorização **vence em 7 dias** e a agenda pede para conectar
   de novo. Não é preciso pedir a verificação do Google para uso próprio.
5. Em **Clientes → Criar cliente**, escolha o tipo **App para computador** e baixe o JSON.
6. Na agenda: engrenagem → aba **Sincronização** → "escolher o arquivo JSON…".
   Ou, no terminal: `./agendactl google-cliente ~/Downloads/client_secret_….json`.
7. Clique em **conectar**. O navegador abre; escolha a conta. Como o app não é verificado,
   o Google avisa: clique em **Avançado → Acessar Agenda (não seguro)** e marque as duas
   permissões: ler as agendas (`calendar.readonly`) e criar/gerenciar só as agendas que o
   próprio app criou (`calendar.app.created`). A agenda não pede para mexer nas suas outras
   agendas. Se o Google recusar o pedido, inclua os dois escopos em **Google Auth Platform →
   Acesso a dados**.
8. Escolha quais outras agendas aparecem (a principal já vem marcada).
9. No outro computador, repita 6–7 com **o mesmo JSON** e a mesma conta.

O arquivo do cliente e o token ficam em `~/.config/AgendaPrototipo/Agenda/`
(`google_client.json`, `google_token.json`), legíveis só pelo seu usuário. "Desconectar"
revoga a autorização no Google, apaga o token e tira os eventos das outras agendas; as
tarefas ficam aqui, mas param de ir para o Google (conectar de novo à mesma conta continua
de onde parou).

Pela linha de comando:

```bash
./agendactl google                          # estado, conta, mão dupla, agendas
./agendactl google-cliente ARQUIVO.json     # instala o cliente OAuth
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
As ferramentas marcam o que só lê e o que apaga (`readOnlyHint`/`destructiveHint`), e
`--db`/`--demo` funcionam antes de `mcp`.

## Roteiro de testes (anote os resultados)

| # | Teste | Mint (desktop) | Mint (T480) | Windows 11 |
|---|-------|----------------|-------------|------------|
| 1 | Só as folhas aparecem; fundo totalmente transparente; sombras suaves | | | |
| 2 | Clicar no vão entre a agenda e os bilhetes atinge a janela de trás | | | |
| 3 | Arrastar pelo papel move o app; posição é lembrada ao reabrir | | | |
| 4 | Canto dobrado muda a escala; após soltar, o desenho fica nítido | | | |
| 5 | Digitar "ação, você, pôr, fé, à" com teclas mortas (US-intl / ABNT2) | | | |
| 6 | `--bench`: tempo até o 1º quadro | | | |
| 7 | `--bench`: memória após 4 s | | | |
| 8 | CPU parada (top / Gerenciador de Tarefas) ≈ 0% | | | |
| 9 | Repetir 6–8 com `--software` | | | |
| 10 | Nitidez com escala do sistema em 125% / 150% | | | |
| 11 | Google: "escolher o arquivo JSON…" abre o seletor **na frente** da agenda (inclusive com "sempre por cima") | | | |
| 12 | Google: conectar com conta real (aviso de app não verificado, autorização, volta para a agenda) | | | |
| 13 | Google: evento criado no celular aparece em até 15 min; apagado no Google some | | | |
| 14 | Google: uma semana depois, continua conectado (app publicado em Produção) | | | |
| 15 | Mão dupla: conectar de novo pede a permissão nova; a "Agenda Insistente" aparece no Google | | | |
| 16 | Tarefa criada aqui aparece no celular em segundos; ✱ deixa amarela; concluir não a tira do celular | | | |
| 17 | Evento criado no celular na "Agenda Insistente" vira tarefa aqui em até 2 min | | | |
| 18 | Tarefa que repete: aparece no celular como repetição; mudar/apagar um dia aqui muda só aquele dia lá | | | |
| 19 | 2º computador: mesma conta e JSON; "juntar" e "usar só o que está no Google" | | | |
| 20 | Sem internet: gravar, reconectar o cabo, a mudança chega ao Google | | | |

Resultados já medidos no desktop (Mint 22.3, X11, GPU NVIDIA):

| Modo | 1º quadro | Memória (RSS) | CPU parada |
|------|-----------|---------------|------------|
| GPU (padrão) | ~0,8 s | ~222 MB | 0 |
| `--software` | ~0,46 s | ~133 MB | 0 |

A diferença de memória vem em boa parte do driver de vídeo carregado no processo.
Para um app quase sempre parado, o renderizador por software pode ser o padrão
mais leve. Isso precisa ser confirmado no T480.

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
- Não dá para arrastar uma tarefa de linha para outra hora (só esticá-la), nem criar um
  bloco arrastando numa área vazia.
- Ainda não há: notificações, tarefas sem horário, desfazer.
- Repetição: sem "2ª segunda do mês" nem "último dia útil". Uma tarefa diária põe ponto em
  todos os dias do calendário.
- Wayland não foi testado. O Mint usa X11 por padrão.
- Google Agenda: sem Google Tasks. Nas outras agendas, a cor é a da agenda (a cor própria
  de um evento é ignorada) e só se lê; eventos de até 60 dias atrás e 400 dias à frente.
  Na agenda das tarefas, dia inteiro e o que passa da meia-noite ficam só leitura. Cada dia mexido de uma repetição antiga custa
  duas consultas ao Google na primeira conexão.
