# Agenda Insistente — contexto do projeto

Converse com o usuário em **português do Brasil**. Ele quer análise crítica: questione
premissas, não valide ideias por padrão e marque o que não foi verificado.

## Visão

Agenda pessoal para desktop com estética **skeuomórfica de caderno de papel desenhado à mão**.
A identidade visual precisa estar na própria construção da interface, não num fundo bege.
O app é **flutuante**: na tela aparecem só as folhas, sem janela ou barra de título.

Composição (canvas lógico 1240×1025):
- **Esquerda:** folha da agenda diária com espiral. Tem o título "AGENDA" com o carimbo
  "INSISTENTE" ao lado, faixa da data com setas, frase do dia e a pauta da **faixa do
  dia** (preferência; padrão 06–24, 36 linhas de meia hora; ver "Horário do dia").
  A divisa da hora vai de ponta a ponta; a linha interna começa depois da coluna das horas,
  e o rótulo da hora fica centrado no bloco, na altura dela.
- **Direita, em cima:** bilhete com o calendário mensal, preso por fita. Clicar num dia muda a agenda.
- **Direita, embaixo:** bilhete "Próximas tarefas", preso por fita. Mostra as importantes ou
  todas as tarefas (preferência), como "06:30 – Evento", com a mesma pauta e fonte da agenda,
  agrupadas por dia: linha forte e inteira entre dias, linhas finas dentro do dia, data
  centrada no bloco. **A altura da linha é a da pauta da agenda** (`UpcomingNote.pitch`
  ligado a `agendaPage.pitch` no Main.qml; 2026-12-12, pedido do usuário): mudou a faixa do
  dia ou as linhas por hora, o bilhete acompanha (e cabem menos linhas com 1 por hora).
  O calendário ficou 25% mais baixo para o bilhete ganhar espaço.

Referência visual: rascunho gerado por IA. É um mood board, não uma especificação.
A barra de título com botões de macOS e Windows ao mesmo tempo era artefato do rascunho.

## Decisões tomadas (com o usuário)

- **Stack: PySide6 + Qt Quick (QML)**, com lógica em Python.
  - Motivo principal: o app flutuante precisa de janela transparente sem bordas, máscara de
    cliques, bandeja e "sempre no topo" no **Linux Mint (X11, Cinnamon)** e no Windows 11.
    O Qt é maduro nisso.
  - No Flutter, multi-janela não é estável, o trabalho de multi-view no Linux está parado
    (só funciona em Wayland) e a transparência com Impeller/Vulkan no Linux não foi confirmada.
  - Tauri foi descartado por causa do WebKitGTK no Linux.
  - Flutter continua como alternativa, caso o Qt falhe nos testes.
- **Fundo de vidro / translúcido: abandonado.** O Cinnamon não tem blur nativo para apps.
  Ficou janela totalmente transparente, só com as folhas.
- **Frase do dia no lugar da prioridade (2026-12-11).** `data/frases.json` tem 578 frases curtas
  (originais + provérbios de domínio público, sem autores). `agenda/quotes.py` escolhe uma por
  data com passo primo: determinística, dias vizinhos em temas diferentes, ciclo de N dias sem
  repetir. Fontes externas (GitHub, Quotable, Wikiquote, Pensador) foram descartadas por licença
  incerta, idioma ou curadoria. A prioridade saiu só da tela: o banco e o controller ainda a têm.
- **Fora da v1:** água, anotações, mais de 4 coisas visíveis no mesmo horário (as outras
  viram "+N"), notificações do sistema, tarefas sem horário.
- **Cada linha vale meia hora (decidido em 2026-12-11; antes eram "2 tarefas às HH:00").**
  1ª linha = HH:00, 2ª = HH:30 (`HALF_HOURS` no controller; no modo de 1 linha por hora, a
  linha vale a hora inteira: `agenda.minutesPerLine`).
  `start_time` é a verdade; `position` só espelha a linha. A migração 3 converteu as tarefas
  da 2ª linha para HH:30. Várias tarefas na mesma meia hora são normais (ver "Colunas").
  Não criar restrição de unicidade por data e hora.
- **Eventos longos (2026-12-11).** `end_time` (migração 4; NULL = 30 min). Até 30 min:
  tarefa de linha, **sempre** com o horário na frente ("☐ 07:00 Café", "☐ 07:15 Remédio").
  Mais de 30 min: bloco (`BlockCard.qml` + `InkBlock`) posicionado **pelo minuto exato**
  (07:15–08:45 começa no meio da 1ª linha das 7h; 08:45–11:00 encosta embaixo). Contorno à
  caneta e aguada translúcida, com a pauta aparecendo. **Importante (2026-12-11, pedido do
  usuário):** fundo de papel igual aos outros; marca-texto só no título e em quatro passadas
  por dentro do contorno (`InkBlock.markerColor`), cuja borda oscila devagar em torno da linha
  (encosta, vaza um pouco, deixa falha fina) e que se cruzam nos cantos (tinta mais carregada);
  tokens `block.marker*`. Concluído = esmaecido e riscado. Título maior; o intervalo vai
  embaixo só se título + horário couberem com folga (`blockPadY`), senão **na frente** do
  título ("☐ 10:00–11:00 Levar…"; na prática, blocos de até ~1 h); sem ícones. Lado a lado **só com sobreposição real** (ver "Colunas").
  Linhas sem coluna livre e sem tarefa própria escondem o editor (`covered`) e são puladas por ↑/↓. Regras em `agenda/layout.py` (puro, `tests/test_layout.py`).
  Atalho digitado: "7:15 x", "7h30 x", "13:00-14:30 x", "13-14 x"; horário sozinho exige
  `:` ou `h`; "24" só como fim ("23-24" = até a meia-noite). Num bloco, horário sozinho move e mantém a duração.
  **Mouse (fase 2, 2026-12-11):** arrastar o bloco pelo corpo (fora do título, caixa e ✱) move;
  a borda de cima muda o início e a de baixo o fim (alças "=" centradas, com o mouse em cima;
  faixas só por dentro do bloco, para dois blocos colados não disputarem o clique; limite de
  arrasto de 2 px nas bordas). Na linha, a alça "=" à esquerda da ✱ estica para os dois
  lados (para baixo = fim, para cima = início) até virar bloco. Encaixe de **5 min**
  (`SNAP_MINUTES`, pedido do usuário; ~3 px por passo na escala 1,0); encolher até 30 min
  devolve à linha. Gravação via `setItemTimes(id, início,
  fim)` em minutos da página, sempre com `Qt.callLater` (gravar recria os delegados dos blocos).
  Testado com mouse simulado em tela virtual; **falta testar com mouse de verdade**.
- **Arrastar para outro horário ou outro dia (2026-12-15, pedido do usuário).** `TaskDrag.qml`,
  um só na janela (tokens `drag`): `LineEntry` e `BlockCard` são as "fontes" (`dragInfo`,
  `dragUpdate`, `dragCommit`, `dragEnd`…) e as MouseAreas chamam `press/move/release`
  (release devolve false = foi clique). **Fora da edição o mouse no texto arrasta** (linha:
  `bodyArea`, `timeArea`; bloco: `moveArea`, `titleArea`); em edição, o mouse seleciona
  texto. Na folha: a tarefa de linha anda de **linha em
  linha, guardando os minutos** (07:15 → 07:45; o ajuste fino é o clique no horário), com uma
  tirinha de papel no lugar de destino; o bloco anda ele mesmo, de 5 em 5 min. Passou da
  borda direita da folha: só a tirinha viaja (a pauta recorta), e a máscara vira a janela
  inteira durante o gesto. Solta num dia do calendário = `agenda.moveToDay` (move, não
  copia; mesmo horário; a página não muda de dia; o dia fica marcado por `flashMs`). Parado
  na seta, vira o mês. **Dia que já passou é recusado** (viraria pendente na hora; mesma
  regra do post-it das pendentes). Série: no horário pergunta o escopo; na data vale só
  aquela vez, sem pergunta (a tirinha avisa). Horário `off`: só muda de data. Google: não
  arrasta. Delegado recriado no meio do gesto (sincronização) desiste do arrasto
  (`sourceGone`). Testes: `tests/test_drag.py` → `drag_check.py` (mouse simulado na janela
  offscreen; `DRAG_SHOTS=<pasta>` grava fotos). **Falta testar com mouse de verdade**,
  inclusive a troca da máscara no Windows.
- **Ficha da tarefa e linhas limpas (2026-12-16, ideia do usuário).** Havia função demais nas
  linhas e pouco espaço. `TaskCard.qml` (tokens `card`): post-it **colado por cima** do bilhete
  "Próximas tarefas" (o usuário não quis que ele fosse substituído), sem véu e sem bloquear:
  clicar em outra tarefa troca a ficha de dono. Um clique numa tarefa, bloco, evento do Google
  ou post-it de dia inteiro abre (`agendaPage.selectTask` → `cardRequested`). Tem horário
  (`TimeRange`), data (clique → `MiniMonth`, também usado nas pendentes), caixa, texto inteiro,
  **local** e **detalhes** sobre a pauta, e embaixo destacar, repetir e, longe, apagar. Some com
  Esc, ×, clique fora (`graceMs` de espera, para trocar de tarefa sem piscar o bilhete de baixo)
  ou sozinha (preferência `cardIdleSec`: 30 s, 1, 2, 5 ou 10 min; padrão 2, na aba Agenda), gravando o que estiver escrito. Cada
  campo grava ao perder o foco; texto vazio **não** apaga a tarefa. Série: em vez da pergunta a
  cada mudança, "alterar: só este dia / este e os próximos" no alto vale para a ficha toda (na
  folha a `ScopeAsk` continua). Com um campo dela em edição (`taskCard.typing`), os atalhos da
  seleção não valem. **Nas linhas e blocos sobraram** caixa, horário e texto; ↻ só como sinal.
  **Removidos:** borracha, ↻ clicável, lupa (e o `ZoomNote.qml`), ✱ e a alça "=" (estes dois
  depois, a pedido do usuário: a ✱ já está na ficha, no botão direito e no Ctrl+I): o que as
  outras decisões dizem deles nas linhas é histórico. **Destacada, a ficha ganha a moldura de
  marca-texto** dos blocos (`MarkerFrame`, tokens `card.marker*`; pedido do usuário). `TaskMenu.qml` (com um
  símbolo na frente de cada ação, pedido do usuário: imagem se acha mais rápido que texto;
  caixa e ✱ mostram como a tarefa vai ficar; `InkGlyph` "pencil" e "calendar", tokens `glyph`): botão direito
  numa tarefa, as mesmas ações ao lado do mouse (Google: só abre a ficha). Testes:
  `tests/test_card.py` → `card_check.py` (`CARD_SHOTS=<pasta>` grava fotos). Foto: `--note
  ficha|menu`. **Falta testar com mouse de verdade.**
- **Pelo meio move, pela borda estica (2026-12-16, pedido do usuário; substituiu a alça "=").**
  Vale na linha (`TaskEditor.pull`: texto e horário, faixa `layout.lineEdge`) e no bloco
  (`BlockCard.EdgeGrip`, faixa `layout.gripReach`, no máximo 1/4 da altura). O cursor é o
  único aviso: mão aberta (mover), ↕ (esticar), dedo (horário), mão fechada (movendo); o
  usuário fez questão dele. **Nunca pôr uma MouseArea por cima da linha ou do bloco:** mesmo só
  com o botão direito ela impõe a seta comum (foi o que sumiu com os cursores; agora é
  `TapHandler`). Durante o gesto, quem dá o cursor é a camada do `TaskDrag`. Apertar na borda ainda não decide nada: puxar na vertical (`layout.edgeStart`)
  estica, puxar para o lado move (é como se chega ao calendário), sem puxar é um clique
  (seleciona; dois editam). Consequência: mover na vertical exige pegar no miolo. A linha só
  cresce; encolher é no bloco ou na ficha. `agendaPage.resizing` = quem está sendo esticado
  (a ficha espera para fechar, como no arrasto).
- **Linha da hora atual (2026-12-16, pedido do usuário).** `NowStroke` (tokens `now`), 1º filho do
  `scroller`: entre o papel e a pauta, nunca por cima de nada (pedido dele), uma passada só. Aguada do vermelho do
  "hoje" (círculo do calendário, número do dia). **O relógio dela (`nowTimer`) é adaptativo:**
  acorda a cada pixel da tela que a linha tem a andar (60000 ÷ px por minuto), entre 5 s e 1 min;
  na tela padrão 1 px leva ~90 s, então atualizar a cada segundo seria trabalho à toa. Anda em
  pixels inteiros, só movendo o item (pintado uma vez). Para em outro dia, nas preferências e com
  a janela escondida. **Abrir a janela mostra sempre o agora** (`DailyPage.arrive`, pedido dele):
  volta para hoje (salvo com um texto pela metade) e deixa a linha a 25% do topo
  (`now.fromTop`; ele fala em "75% de altura"), se a pauta rolar. Fora da faixa do dia, não aparece. `--clock HH:MM` (com `--snapshot`) e
  `agendaPage.fakeMinute` fingem a hora. Testes: `tests/test_now.py` → `now_check.py`.
- **Links (2026-12-16, pedido do usuário).** `agenda/links.py` (puro, `tests/test_links.py`)
  acha os endereços; posições em UTF-16, como o QML. **Só http/https abrem** (`safe_url`, em
  `controller.openLink`): o texto pode vir de um convite de outra pessoa. A dica mostra o site de
  verdade. Na linha e no bloco: `LinkedText` por cima do campo (pedaços em PlainText) e `LinkSpot`
  na MouseArea que já existe; clique no link abre e não seleciona, arrastar por ele continua
  movendo. Na ficha: `LinkInk` (QSyntaxHighlighter, pinta sem mudar o texto); em edição, só com
  Ctrl. Nos bilhetes "Próximas" e pendentes o link é só texto. `plain_details` guarda o endereço
  de `<a href>` ("aqui (https://…)"). `MAX_TITLE` 120 → 500 (link colado era cortado em
  silêncio); um computador ainda na 1.2.0 mostra só os 120 primeiros.
- **Local e detalhes (2026-12-16).** Colunas `location` e `details` em items e series (migração
  10), até 300 e 8000 caracteres; no Google, `location` e `description`. **NULL = nunca lido nem
  escrito aqui e não é enviado** (`event_body`), senão a atualização apagaria o que foi escrito no
  celular antes dela; "" apaga lá. Por isso a migração 10 também tira o syncToken e os etags: a
  próxima sincronização lê tudo de novo; `g_learn` guarda o que o envio devolve. O banco guarda a
  descrição como veio (o Google usa HTML); `service.plain_details` a mostra como texto, e a
  formatação só se perde se o texto for mudado aqui. Não verificado no Google real: se
  `description: ""` no patch apaga o campo, e como o celular mostra as quebras de linha.
- **Um clique seleciona, dois editam (2026-12-15, pedido do usuário: abrir a edição num
  clique só incomodava).** `DailyPage.selectedId` guarda só o id (gravar recria os delegados;
  `onDayChanged` segue o id novo da série); `LineEntry`/`BlockCard` têm `selected` e
  `act(what)` ("edit", "erase", "done", "important"), usado pelos atalhos da seleção (Enter/F2,
  Delete, Ctrl+D, Ctrl+I, Esc) e pelos da edição. Visual: `InkCorners` (tokens `select`) e os
  ícones à vista; na coluna estreita eles só entram depois do prazo do duplo clique
  (`selectionSettled`), senão o 2º clique cairia num ícone. A seleção some ao clicar fora, ao
  editar qualquer campo da pauta ou ao trocar de dia. A pergunta da série vem nos dois
  cliques. **Continuam num clique só:** linha vazia (escrever), horário (ajuste), ícones e
  eventos do Google (post-it de leitura).
- **Colunas (2026-12-11, pedido do usuário; substituiu o "+N" escondido).** Tudo o que se
  cruza no horário (tarefas de linha, que contam como a meia hora inteira, e blocos) divide a
  largura em colunas iguais, **até 4** (`MAX_COLUMNS`). As tarefas de linha escolhem coluna
  primeiro (ficam à esquerda) e os blocos depois, cada um na primeira coluna livre do seu grupo
  de sobreposição. **Ordem (pedido do usuário):** a tarefa mais cedo à esquerda, as outras pelo
  horário (empate: a criada antes); os blocos ficam fora dessa ordem, depois das tarefas.
  Além de 4, o excedente vira "+N" na última coluna.
  O texto que não cabe usa a lupa. O papel `entries` do SlotsModel lista as tarefas que começam
  na linha, com `col`; `ncols`, `freeCol` (campo vazio para escrever, ou -1) e `covered`.
  **"+" na frente da caixa (2026-12-12, pedido do usuário):** linha com tarefa, sem coluna
  livre e com menos de 4 colunas (`canAdd`) mostra um "+" fixo no lugar do "+" do bloco.
  Clicar abre uma coluna vazia a mais (`setOpenLine` → `layout_day(open_line=…)`, que a trata
  como tarefa: os blocos do horário estreitam) e põe o cursor nela. Escrever cria a tarefa e
  fecha; clicar fora ou ir para outra linha recolhe (`DailyPage.openLine`, mesma regra do bloco
  aberto; uma coisa aberta de cada vez). QML: `TaskLine` (campo
  vazio + Repeater de `LineEntry`), `DailyPage.colX/colW` para os blocos. Gravar recria os
  delegados das tarefas: `TaskLine.apply` grava com `Qt.callLater` e devolve o cursor à
  tarefa. Em coluna estreita (`TaskEditor.compactTools`), a ✱ não aparece ao passar o mouse
  (só na edição ou se importante), senão o texto encolheria e a lupa fugiria do cursor.
- **"+" ao lado do bloco (2026-12-11, ideia do usuário).** Um bloco de largura inteira cobre as
  linhas e impedia criar outra tarefa no mesmo horário. Solução: "+" fixo fora do bloco,
  espelhando a caixa, junto da hora (`BlockCard.splitGlyph`). Clicar manda o bloco para a
  metade direita (`setSplit` → `layout_day(split=…)`) e põe o cursor na 1ª linha liberada; o
  "+" some (sem "−"). Clicar fora das linhas liberadas (`shell.windowPressed`, filtro de eventos
  na janela) ou levar o cursor a outra linha recolhe (`DailyPage.closeOpenBlock`). Trocar de
  dia também. Com tarefa escrita ao lado, o bloco fica na metade pela regra normal de
  sobreposição. Só aparece no bloco sozinho, de largura inteira. Rejeitados: clique no corpo criar
  tarefa (ambíguo com editar) e bloco sempre estreito (desperdiça espaço).
- **Lupa e post-it (2026-12-11, ideia do usuário; substituídos pela ficha em 2026-12-16).** Texto que não cabe (linha ou título de
  bloco), fora da edição, termina em "…" (um `Text` com elide por cima do `TextInput`
  transparente, que continua recebendo o clique) seguido de uma lupa (`InkGlyph "loupe"`).
  A lupa abre `ZoomNote.qml` no centro do canvas, **no mesmo padrão do bilhete "Próximas
  tarefas"** (papel bege, fita, canto dobrado, horário como título em Kalam 32, data como
  subtítulo, ✱ se importante; o amarelo torto foi rejeitado). ~370×430. Editável: o título é
  "início – fim" (também nas tarefas curtas), um `TimeRange.qml` (dois `TimeField.qml`), que
  **não aceita digitação** (pedido do usuário: o campo de texto livre era falho): marca-texto
  na parte em ajuste, setinhas ▲▼ (InkArrow girada), roda do mouse, ↑/↓ e ←/→; **para baixo = mais tarde**
  (▼, ↓, roda para baixo; invertido em 2026-12-12 a pedido do usuário, como a página); hora de 1 em 1,
  minutos de `snapMinutes`. **Mudar o início move a tarefa (o fim vai junto, como no Google
  Agenda); mudar o fim estica/encolhe** (fim ≥ início + 5 min, dentro da página). Tarefa de
  uma linha só (até 30 min) mostra **só o início** (`TimeRange.showEnd`); para virar bloco,
  a alça da linha. No post-it
  grava com `setItemTimes` ao sair do horário/Enter/fechar, Esc desfaz. E o
  texto (`TextEdit` com quebra; pauta no `lineSpacing` da fonte para o texto pousar nas linhas;
  limite de 120 como as linhas). Enter grava, Esc desfaz (sem edição, fecha), clicar fora grava
  e fecha, apagar o texto apaga a tarefa. **Esmaecer = véu branco, não transparência** (pedido
  do usuário: com opacidade a área de trabalho aparecia): `SheetVeil` (mesma geometria da
  PaperSheet, por cima do conteúdo) + propriedade `veil` dos InkItem (espiral, fitas; pinta com
  CompositionMode_SourceAtop). Sem shader, para funcionar também com `--software`. Tokens em
  `zoom`. Aberto, o post-it entra na máscara.
- **Borracha para apagar (2026-12-12; desde 2026-12-16 só na ficha) (pedido do usuário; o × perto da ✱ foi descartado
  por ele como perigoso e apertado).** `InkGlyph "eraser"` (borracha na diagonal, ponta com
  aguada `erase.tipColor`, farelos), no **fim da linha, com um vão de ~2 ícones vazios
  antes da ✱** (`erase.iconGap` 40; pedido do usuário: colada na ✱ não ficou bom, e o vão
  destaca a ✱); no bloco, no canto de cima, com o mesmo vão. Ordem: … = ↻ ✱ [vão] borracha. Aparece como a ✱ e o ↻ (mouse em cima ou edição; coluna
  estreita, só na edição), em `inkFaint`, `accent` com o mouse em cima; o espaço fica
  reservado (`eraseRoom`) para o texto não pular. Só em tarefa gravada e fora do Google
  (só leitura). Também Ctrl+Delete. Abre `EraseAsk.qml` (como o `TimeEditor`: papelzinho
  junto da borracha, véu nas folhas, entra na máscara): "Apagar esta tarefa?" + título;
  **"não" vem marcado** (Enter sozinho não apaga); apagar ganha marca-texto avermelhado
  (`erase.dangerMarker`). Tarefa que repete: "só este dia / este e os próximos / não"
  direto, sem a pergunta de escopo. Grava com `Qt.callLater(agenda.deleteItem(id, escopo))`.
  Sem desfazer (exclusão lógica; `restaurar` na CLI). Diferença conhecida: no post-it das
  pendentes o × ainda exclui sem confirmação.
- **Dicas ao parar o mouse e realce dos ícones (2026-12-12, pedido do usuário).** Uma
  tirinha de papel (`HoverTip.qml`, uma só na janela, `hoverTip` no Main; tokens `tip`)
  aparece acima do ícone depois de `tip.delayMs`; some ao sair, ao clicar (`shell.
  windowPressed`) ou se o ícone sumir; entra na máscara (`placed` → `updateMask`). Nos
  ícones, `TipHover { tip: … }` (HoverHandler que também põe a mãozinha); onde um MouseArea
  cobre o item, `hoverTip.show/hide` no `onContainsMouseChanged`. Textos (o usuário pediu
  "tarefa/atividade"; ficou só "tarefa"): caixa "Marcar/Desmarcar como concluída", ✱
  "Destacar esta tarefa"/"Tirar o destaque", ↻ "Repetir esta tarefa" ou "Tarefa recorrente:
  se repete em intervalos definidos (toda segunda)" (regra por `repeatText` do controller),
  borracha "Apagar esta tarefa", horário, lupa, alça, "+", engrenagem, setas do dia,
  marcador das pendentes, – e ×. Realce: a ✱ acende com o mouse em cima (`InkStar.hot`, cor
  do destaque com `tip.starHotAlpha`; já destacada, escurece), a caixa e a alça passam a
  `ink`; ↻, borracha, lupa e "+" já reagiam.
- **Ajuste de horário no lugar (2026-12-11, pedido do usuário).** Clicar no horário pequeno de
  uma tarefa (linha: `TaskEditor.timeArea`; bloco: clique sem arrastar no `timeText`, arrastar
  por ele continua movendo) abre `TimeEditor.qml`: o mesmo `TimeRange` grande do post-it, sobre
  um pedacinho de papel, com o primeiro dígito onde estava o horário pequeno; véu branco nas
  folhas. Já abre com a hora do início ativa. Enter ou clicar fora grava, Esc cancela. Entra
  na máscara quando aberto.
- **Fim de semana no calendário (2026-12-12, pedido do usuário).** Não é "folga" (o usuário
  trabalha sábado e domingo): só marca onde a semana começa e termina. Cada célula de sábado e
  domingo ganha um **rabisco feito às pressas** (`Scribble`): vaivém diagonal contínuo, traços
  tortos, voltas que passam ou não chegam na borda, às vezes uma 2ª passada parcial; muda por
  dia (seedKey com a data). Cor **verde-água** (`calendar.weekendColor`), escolhida por não
  existir entre as cores do marca-texto nem nos outros realces: **não adicionar essa cor a
  `marker.choices`**. Rejeitado: faixa vertical clara de marca-texto descendo as colunas.
- **Pendentes (2026-12-12, ideia do usuário; desenho meu, aceito "para testar").** Pendente =
  tarefa não concluída de **dia anterior**, **inclusive eventos longos** (pedido do usuário; eu
  tinha deixado de fora); as de hoje que passaram da hora ficam de fora (já estão na página).
  Com pendências, um marcador adesivo vermelho (`StickyFlag`, tokens `pending`) sai pela borda
  de cima da folha da agenda, à esquerda ("9 pendentes"); some com zero e entra na máscara.
  **Treme "de frio" a cada 6,5 s** (testados 3 s e 10 s) (pedido do usuário, para incomodar): rajada forte de 400 ms
  (±4°), pausa de 150 ms, rajada de 300 ms mais fraca (70% → 0) que desacelera e termina suave
  (InOutSine/OutSine). A escala **bate como coração** ("tum-tum"): sobe rápido a 1,15 na 1ª
  rajada, desce suave até a pausa, sobe a 1,13 na 2ª e volta a 1 suave no fim
  (tokens `pending.shiver*`, `shiverScale2`). Pausa com o mouse em
  cima, com post-it aberto (véu) e com a janela escondida/minimizada. O tremor fica num item
  interno; o externo, parado, entra na máscara com margem para o tamanho máximo.
  Clicar abre `PendingNote.qml` (padrão do post-it da lupa, véu nas folhas): agrupada por dia
  como as "Próximas tarefas"; a caixa conclui, com o mouse em cima aparecem relógio
  (reagendar) e × (exclusão lógica, sem confirmação; não há desfazer). Reagendar, no próprio
  post-it: atalhos hoje/amanhã/+1 semana, mês com dias passados apagados, horário com o
  `TimeRange`, já com o horário original (evento longo: início e fim; tarefa de linha: só o
  início), então muitas vezes só a data muda; move, não copia (`controller.reschedule`).
  Ações em massa embaixo ("concluir todas", "todas para hoje") pedem 2º clique em
  `pending.confirmMs`. Dias com pendência ganham ponto vermelho no calendário (`hasPending`).
  Lembretes no modo "só atrasadas" contam também as pendentes (mesma regra).
- **O diferencial: a agenda aparece sozinha (2026-12-11).** Não é um app passivo.
  `agenda/reminders.py` (tique de 20 s) pede `shell.popUp()`, que restaura a janela e a deixa
  "por cima" (`shell.popupActive`) até o usuário ativá-la. Regras em `agenda/prefs.py`:
  pendências a cada 1/2/3 h (contadas da última vez que apareceu ou que o usuário a usou;
  escopo "todas de hoje" ou "só atrasadas"), aviso N min antes de cada tarefa (não/na hora/
  5/15/30), não incomodar com tela cheia ou com "programas com prioridade" (`agenda/blockers.py`,
  sem dependências: /proc e xprop no Linux, tasklist e SHQueryUserNotificationState no Windows),
  e aparecer assim que o bloqueio acabar. Na dúvida, os bloqueios deixam aparecer.
  **Programa com prioridade bloqueia só enquanto é a janela em uso (1.1.0, 2026-12-13,
  pedido do usuário):** minimizar, trocar de janela ("parou a videoaula para abrir o
  Spotify") ou fechar libera, e a agenda aparece em seguida. `blockers.foreground_names`:
  Windows = GetForegroundWindow → processo (user32/kernel32 por ctypes, ~1 ms; medido aqui);
  X11 = `_NET_ACTIVE_WINDOW` → `_NET_WM_PID` (/proc) + `WM_CLASS`. Sem saber a janela ativa
  (Wayland, sem xprop) vale a regra antiga, estar aberto. Com um aviso segurado, o
  `Reminders` confere a cada 3 s (`DEFERRED_MS`), não só no tique de 20 s. Não verificado:
  apps UWP no Windows (a janela é do ApplicationFrameHost) e Flatpak no X11 (pid do sandbox).
  **"Mostrar a agenda a cada → nunca" (revisto em 2026-12-13, o usuário tinha entendido
  errado antes):** `nagIntervalMin` 0 = sem as aparições a cada X horas e sem as cutucadas;
  o aviso antes de cada tarefa continua. Desligar tudo é desmarcar "Ligar os lembretes".
- **Cutucadas (1.1.0, 2026-12-13, pedido do usuário).** Mesmo sem nada por fazer, a agenda
  aparece "do nada" para a pessoa não esquecer que tem agenda: 4 h sem aparecer nem ser usada
  (`NUDGE_FIRST`; uso = ativar a janela ou gravar algo, `controller.localChanged` →
  `noteSeen`; aparecer por outro motivo também zera), e, se seguir sem uso, mais uma 6 h
  depois (`NUDGE_AGAIN`). No máximo 2 por dia, só dentro de `dayStart`–`dayEnd`, nunca com
  "nunca" nem com bloqueio (espera; não conta). Post-it amarelo `NudgeNote.qml` (tokens
  `nudge`), "Psiu!" + frase + "— sua agenda"; "anotar agora" = `DailyPage.writeNow()` (hoje,
  linha da hora atual); "agora não"/Esc/clicar fora fecha; não fecha ao perder o foco.
  Frases em `data/cutucadas.json` (50, curtas, originais, neutras em gênero; divertidas e às
  vezes sarcásticas), escolhidas por `agenda/nudges.py` com passo primo sobre um contador
  guardado em `QSettings` (`nudge/count`). Testes em `tests/test_reminders.py`.
  Obs.: como o `popUp` ativa a janela, clicar no post-it já conta como uso; na prática a 2ª
  cutucada costuma vir 4 h depois, não 6 h (não verificado na tela real).
- **"Quer mesmo que eu pare de te lembrar?" (1.1.0, pedido do usuário; refeito em
  2026-12-13).** Escolher "Mostrar a agenda a cada → nunca" **ou** desmarcar "Ligar os
  lembretes" abre `NeverAsk.qml` (post-it vermelho, tokens `never`). **Pergunta clara em
  cima, birra embaixo, respostas que dizem o que acontece** (o usuário rejeitou "Ah, é
  assim?" como pergunta e "pode parar de insistir" como resposta: "se tive que fazer força
  pra entender, tem gente que não vai entender"). Pergunta fixa: "Quer mesmo que eu pare de
  te lembrar?" (nunca) / "Quer mesmo desligar todos os meus avisos?" (caixa). A birra tem
  personalidade, não informa (ressentida, provocativa: "Depois não vem reclamar que vive
  esquecendo as coisas."): `data/birras.json` (12; metade sugere desinstalar,
  `"desinstalar": true`, só quando dá para desinstalar), objeto `sulks`
  (`agenda/nudges.Sulks`, contador `never/count`). Respostas: "sim, só me avise na hora das
  tarefas" (nunca: `nagIntervalMin` 0; "sim, pode parar" se o aviso por tarefa está
  desligado) ou "sim, desligar todos os avisos" (caixa: `nagEnabled` falso); "não, pode
  continuar me lembrando" (vem marcado); "não quero mais: desinstalar a agenda" (2º clique
  confirma; o aviso "o Windows ainda vai confirmar…" só com ela escolhida, com o lugar
  reservado para o post-it não mudar de altura). **Marca-texto vermelho**
  (`never.dangerMarker`) no "sim" e no desinstalar, azul no "não": o mesmo azul em todas
  confundia. Desinstalar: **só na versão instalada** (Windows compilado = abre o
  desinstalador do Inno, `UninstallString` do AppId; ele confirma, fecha a agenda com
  `--sair` e pergunta pelos dados); AppImage = desliga o início automático, apaga o
  `.AppImage` e encerra (dados ficam; escolha do usuário); rodando do código, `--demo` ou
  `--db` a opção some (de propósito). Foto: `--snapshot … --note cutucada|nunca|desligar`
  (finge o desinstalador do Windows).
- **Post-it não cai sempre no mesmo lugar (1.1.0, 2026-12-13, pedido do usuário: "dar a
  ideia de movimento").** **Regra para post-it novo:** `PostItJitter` (deslocamento e
  inclinação sorteados a cada abertura, tokens `postit`; sorteio fora da pintura, então não
  fere a regra do `seedKey`). Os de papel colante (cutucada, birra) mudam lugar e ângulo;
  os de fita (lupa, pendentes, repetir) mudam lugar e o ângulo da fita, sem girar o papel
  (giraria o texto em edição). Os presos a um elemento (horário, borracha, escopo) não.
- **Seletor no bilhete "Próximas tarefas" (1.1.0, pedido do usuário).** "TODAS | ✱
  IMPORTANTES" embaixo do título (saiu da aba Agenda); a escolhida ganha `MarkerScrub`:
  duas passadas de marca-texto tortas, uma indo e outra voltando, mais carregadas onde se
  cruzam ("como se tivessem tentado pintar"; uma linha só destacava pouco). Tokens `scrub`.
- **Programas com prioridade:** escolhidos numa lista com caixas de seleção (`AppPicker.qml`),
  não digitados. `agenda/apps.py` lê os .desktop (sistema, usuário, Flatpak, Snap) e guarda
  por programa as "chaves" de processo (binário do Exec, `--command=` do Flatpak, TryExec,
  StartupWMClass, apelidos como libreoffice→soffice.bin). Seleção em `prefs.blockedApps` como
  JSON `[{id, name, icon, keys}]` (o formato antigo, nomes por vírgula, ainda é lido). Ícones
  pelo provedor `image://appicon/`. Windows: só os programas com janela aberta (não verificado).
- **O × não encerra: esconde na bandeja (2026-12-11).** O app continua rodando e os lembretes
  seguem. Encerrar é "Encerrar a agenda" no menu da bandeja (ou do botão direito). Sem
  bandeja no sistema, o × minimiza. Ctrl+Q ainda encerra.
- **Preferências:** engrenagem no canto esquerdo da folha vira a página (`SettingsPage.qml`).
  Gravam na hora em `Agenda.conf`, grupo `prefs`. **Em abas de pasta de arquivo (2026-12-12,
  pedido do usuário):** Aparência (tamanho da agenda na tela = `shell.scale` em %, que saiu
  do menu da bandeja na 1.1.0; letra das tarefas; marca-texto, opções em
  `theme.marker.choices`) · Agenda
  (horário do dia, linhas por hora, prazo do bilhete "Próximas tarefas"; todas/importantes
  fica no próprio bilhete) · Lembretes (regras, não
  incomodar, programas com prioridade → `AppPicker` como subpágina, testar) · Sincronização
  (`GooglePage` embutida, `embedded: true`). Desenho: `FolderTabs` (PaperKit, tokens
  `folder`): abas de trás com tom de sombra, a da frente aberta para o corpo da pasta; largura
  das abas pelo negrito (não andam ao trocar). `sp.tab` fica guardada enquanto o app roda;
  Ctrl+Tab / Ctrl+Shift+Tab trocam. `--settings aparencia|agenda|lembretes|sincronizacao|
  apps|google` no snapshot.
- **Horário do dia (2026-12-12, pedido do usuário).** A página é o **dia do calendário**
  (00:00–24:00; minuto da página = minutos desde 00:00; como fim, "00:00" = 1440). Antes ia
  das 06:00 à 01:00 do dia seguinte; a **migração 9** (`_m9_calendar_day`, função Python)
  passou para o dia seguinte as tarefas e séries com início antes das 06:00 (dias da semana,
  dia do mês, datas, `series_date`) e fez terminar à meia-noite as que iam até 00:01–05:59;
  não sobe `g_rev`. Uma tarefa não passa da meia-noite. A tela mostra só a faixa
  `prefs.dayStart`–`dayEnd` (padrão 6–24; de 0 a 24, mínimo 6 h, `prefs.day_view`); o que
  cai fora vai para a 1ª ou a última linha com `off` (marca-texto vermelho), e o bloco
  cortado pela faixa fica `off` (sem arrasto nem alças). **Linhas por hora**
  (`prefs.linesPerHour`: 1 a 4 desde 2026-12-16; 0, o antigo "automático", vale 2). Com 3 ou 4 a
  linha (20/15 min) é menor que a tarefa sem fim: **até 30 min continua sendo tarefa de linha**
  (`layout.line_limit`, `agenda.lineLimit`), na linha do início; senão toda tarefa viraria bloco.
  **Letra e rolagem (1.1.0, pedido do usuário; substituiu o "automático", que passava a 1
  linha por hora em tela pequena):** `prefs.fontSize` (12–24, padrão 14 = `type.baseSize`;
  Preferências → Aparência) reescala os tokens de `theme type.scaled` (letra, horas, caixa,
  ✱, borracha, lupa, coluna das horas, `linePitch`…): `Theme.to_qml(font_size)`, e o
  `main.py` troca o mapa `theme` quando a preferência muda (as ligações se refazem). A
  folha não muda de tamanho: pitch = max(`linePitch` escalado, altura ÷ linhas) — faixa
  curta continua esticando; faixa que não cabe **rola** (`DailyPage.scrollY`, recorte
  `pautaView`, conteúdo `scroller` nas coordenadas da página; roda do mouse, barra fina
  arrastável na margem direita, ↑/↓ levam junto). Para sempre em **linha inteira**
  (`maxScroll` arredondado para cima: embaixo pode sobrar papel em branco). **Ao aparecer**
  (sair de oculta/minimizada, `shell.appeared` no `popUp` e no ícone da bandeja) a hora
  atual fica a **25% do topo** do que se vê (75% mostra o que vem; exemplo do usuário: 10 h
  na tela, 8:30 → das 6 às 16). Com 14, a tela é igual à de antes. O Google: evento que passa da meia-noite vira um pedaço por dia, `off`; 24 h ou
  mais vira post-it de dia inteiro. `rrule.PAGE_BOUNDARY_H = 0` (o deslocamento de dia ficou,
  sempre zero). Lembretes: o momento é data + hora, sem ajuste.
- **Importante:** "destacar" na ficha, no botão direito ou Ctrl+I (sem ✱ na linha) passa marca-texto (`InkMarker`) sobre o
  texto. As "Próximas tarefas" mostram as não concluídas **a partir de amanhã** (importantes ou
  todas), até o número de linhas que cabem no bilhete (~20; era 6 até 2026-12-11). No modo
  "todas", as importantes ganham marca-texto. Tarefas do próprio dia não entram na lista.
- **Visual:** geometria por código, matéria por textura, ornamento por vetor.
  - Irregularidade **determinística**: `seedKey` por elemento, e ruído em função do comprimento
    do traço, em unidades lógicas. Nunca usar `random()` durante a pintura.
  - Traços com largura variável, no estilo "caneta", não o tremido do rough.js.
  - **Desempenho (2026-12-12):** `InkItem.paint` não pinta item invisível (o Qt pinta itens
    com `visible: false`; eram ~3/4 da pintura ao abrir) e repinta em `visibleChanged`;
    `hash01` com `lru_cache`; passo maior onde a onda é longa (pauta 12, `InkBlock` 5:
    diferença ≤ 24/255 por pixel). Ao criar item novo, preferir passo compatível com o
    comprimento de onda.
  - **Cabeçalho, versão atual (2026-12-12, desenho do próprio usuário):** `PageHeader.qml`
    (tokens `layout.dailyHeader`): "AGENDA" com a assinatura "Insistente" embaixo, divisor,
    número do dia grande em vermelho, dia da semana, mês e ano, setas. Substituiu o carimbo
    descrito abaixo (o `RubberStamp` e os tokens `stamp` continuam no código, sem uso).
    Preferências usam `SettingsHeader.qml`/`SettingsSection.qml` (também do usuário).
  - **Cabeçalho, versão anterior (2026-12-12, pedido do usuário):** "Agenda Insistente 2026" em Kalam
    grande não caiu bem; um cabeçalho "impresso" pequeno também foi rejeitado. Ficou
    "AGENDA" (Fredericka the Great, `layout.titleSize` 44) e, ao lado, um
    **carimbo** "INSISTENTE" (`RubberStamp`, tokens `stamp`: vermelho, borda dupla à mão,
    tinta falhada pelo seed, −7°). O título fica centrado (alinhado com a faixa da data) e o
    carimbo à direita: centrar os dois juntos punha o título em cima do marcador das
    pendentes. Sem o ano (o calendário mostra '26). Faixa da data menor e mais baixa
    (pedido do usuário: "muito grande e muito pra cima"): `layout.ribbonY/ribbonH/
    ribbonArrowW/H/ribbonTextDy`, `dateSize` 18; `firstLineY` 194 para os post-its de dia
    inteiro não encostarem nas pontas da faixa. "PREFERÊNCIAS" usa o mesmo título:
    título menor que as abas foi rejeitado. (Os títulos das subpáginas, como "PROGRAMAS COM
    PRIORIDADE", ainda são Kalam de 30 px.)
  - **Itens do PaperKit: métodos ligados a sinais precisam de `@Slot()`.** Sem ele, um item
    que ganha propriedade na declaração QML (`FolderTabs { property real x: … }`) vira um
    subtipo `Classe_QML_N` e o PySide não acha o método: a ligação existe e fica muda (foi
    o bug das abas que só apareciam depois de trocar de aba).
- **Fontes:** em `fonts/` (licença OFL), todas cobrem os acentos do português.
  **Fredericka the Great** (papel `title`, só peso regular: sem `font.bold`) nos títulos
  grandes das folhas: "AGENDA", "PREFERÊNCIAS", mês do calendário, "PRÓXIMAS TAREFAS"
  (escolha do usuário, 2026-12-12, para trocar a Kalam grande). **Kalam** (`display`) nos
  títulos médios e pequenos (seções, abas, post-its, carimbo); **Patrick Hand** (`body`) no
  texto e nos números. Obs.: `QRawFont.supportsCharacter` erra fora do ASCII no PySide;
  para conferir glifos, use `glyphIndexesForString` (≠ 0).
- **Escala:** o canvas inteiro é escalado de forma uniforme (`shell.scale`, de 0.5 a 1.8).
  **Cresce em volta do mouse (1.1.0, 2026-12-13, pedido do usuário: a janela "pulava" e
  era preciso reposicionar o mouse a cada clique):** o ‹ › de "Agenda na tela" e Ctrl +/−/0
  usam `shell.scaleAround(s)`: o ponto da tela sob o mouse fica parado e a agenda se expande
  para todos os lados (`shell.anchored_geometry`, posição e tamanho num `setGeometry` só,
  antes da escala); mouse fora da janela = em volta do centro. Pode passar da borda da
  tela, de propósito. O arrasto pelo canto dobrado continua usando `scale` (cresce do canto
  de cima à esquerda). O `NumberField` tem largura fixa para o número (o maior texto
  possível), senão "95 %" → "100 %" empurrava a seta ›.
  As texturas só são regeneradas quando o redimensionamento para (`renderScale`, ~150 ms).
- **Repetição (2026-12-12, pedido do usuário).** A série (tabela `series`, migração 5) guarda
  a regra; os dias são **calculados** (`agenda/recurrence.py`, puro, `tests/test_recurrence.py`),
  como no Google Agenda. Dia não tocado tem id virtual `r:<série>:<AAAA-MM-DD>`; qualquer
  gravação o "materializa" num item com `series_id`/`series_date` (o dia da série que ele
  substitui, mesmo se movido; apagado = "não acontece"). `AgendaService.renamed` + 
  `controller.resolveId` seguem o id novo. Regras: todo dia, a cada N dias, dias da semana,
  todo mês no dia X (mês curto: último dia), todo ano; fim nunca / N vezes / data.
  **Decisões do usuário:** (1) cada dia perdido é uma pendente própria, agrupada por dia
  (não só a última); (2) **ao clicar para editar** uma tarefa que repete (texto, ✱, horário,
  esticar/arrastar, lupa), a agenda pergunta antes "só este dia / este e os próximos"
  (`ScopeAsk.qml`, chamado como `scopeAsk.ask(item, cb, cancel)` de qualquer componente;
  arrastar pergunta ao soltar, e desistir desfaz). Concluir não pergunta (vale para o dia).
  "Este e os próximos" divide a série no dia (`_split_at`: a antiga termina na véspera, a
  cópia leva os dias já tocados dali em diante; dias ajustados à mão mantêm o que foi mudado
  à mão). (3) Nas "Próximas tarefas", só a próxima vez de cada série. Post-it "Repetir"
  (`RepeatNote.qml`, ↻ ao lado da ✱): regra nova vale do dia clicado em diante; "não repetir
  mais" apaga os dias seguintes e deixa o clicado avulso. Escopo nos slots do controller é
  parâmetro opcional (`@Slot` empilhado) e nos comandos `scope`/`--escopo`. CLI: `repetir`,
  id curto `<série>@<data>`. Fora: "2ª segunda do mês", "último dia útil".
- **Google Agenda (2026-12-12, decisões do usuário).** Primeiro foi feita a mão única (só
  leitura); o usuário mostrou que ela não servia ao objetivo dele: **a mesma agenda em vários
  computadores (casa e trabalho), com o Google Agenda como banco de dados**. Escolheu o
  Calendar em vez do Drive por ficar integrado à agenda real (o argumento dos feriados não
  decide: eles vêm de qualquer forma pela leitura). Hoje há duas partes:
  **Mão dupla das tarefas** (`agenda/gtwoway.py`, `agenda/rrule.py`). Decisões do usuário:
  (1) agenda própria **"Agenda Insistente"** criada pelo app (achada pela marca
  `agenda-insistente/v1` na descrição); (2) evento criado no celular nela vira **tarefa
  completa**; (3) as outras agendas continuam **só leitura**; (4) ✱ = **colorId "5"**
  (Banana), concluída = `extendedProperties.private.agendaDone`; (5) na 1ª conexão vão as
  tarefas **de hoje em diante + pendentes** (avulsas concluídas do passado ficam só locais);
  (6) **2º computador** traz o que está no Google e, se tiver tarefas próprias, pergunta
  **juntar ou descartar** (`NeedsChoice`, meta `needs_choice`). Decisões minhas, aceitas:
  conflito = vale a mudança mais recente (`updated_at` local × `updated` do Google); sem
  internet = fila; repetição do celular que a agenda não entende = série `freq='dates'` (dias
  calculados pelo Google; só muda dia a dia, `GOOGLE_RULE`); ciclo rápido de 2 min + envio
  3 s depois de gravar na tela (`controller.localChanged`); cópia do banco antes da 1ª vez;
  escopo novo `calendar.app.created` exige **conectar de novo** (estado `reconnect`).
  Mecânica: contador de revisões `g_rev`/`g_pushed` em items e series (sujo = `g_rev >
  g_pushed`; `repo.update` etc. sobem `g_rev`; `g_apply_*`, que gravam o que veio do Google,
  não); eco reconhecido pelo `g_etag`; ciclo = ler (`events.list` com syncToken,
  `singleEvents=false`, `showDeleted=true`; 410 = leitura completa + conferência) e depois
  enviar; id do evento = uuid sem hífens (inserir de novo dá 409 → patch); dia de série =
  instância achada por `events.instances` pelo `originalStartTime`; tirar a cor = GET + PUT
  (patch não apaga campo). Evento da agenda própria que não cabe numa tarefa (dia inteiro,
  passa da meia-noite) não vira tarefa: aparece pela leitura (`gcal.task_slot`).
  Agenda própria recriada ou de outra conta (`last_own` diferente) = vínculos esquecidos
  (`g_unlink_all`), senão a conferência apagaria tarefas locais. (Até 2026-12-12 as tarefas
  00:xx andavam um dia no Google, `shift`; com a página = dia do calendário, o deslocamento
  é zero.) Trava de arquivo `gcal.sync_lock` entre app e CLI. Desconectar para a mão dupla e
  mantém os vínculos.
  **Leitura das outras agendas** (a mão única de antes, igual), escolhidas numa lista (a
  principal vem marcada; a agenda própria não aparece nela). Horários sempre em
  **Brasília** (`timeZone=America/Sao_Paulo` na API; `tzdata` no Windows). Na página:
  - com horário: como tarefa/bloco, **ponto na cor da agenda** no lugar da caixa (`InkGlyph
    "dot"`, `customColor`), sem ✱/↻/alça/arrasto (`locked` no TaskEditor, `readonly` no
    BlockCard); clicar abre o post-it da lupa em modo leitura (quando, agenda, local);
  - **fora da faixa do dia: na 1ª (ou última) linha, horário real com marca-texto vermelho**
    (`off`, `google.offMarker`); o que passa da meia-noite aparece cortado nos dois dias,
    também vermelho;
  - **dia inteiro e vários dias: post-its no cabeçalho (2026-12-12, ideia do usuário; trocou
    a faixa de 1/4)**: `AllDayStickers.qml` + `StickyNote` (tokens `sticker`), de cada lado
    da frase do dia, embaixo das setas, passando um pouco por cima da 1ª linha; a frase
    estreita (`layout.stickerQuoteW`, quebra em 2 linhas). **O 1º vai à direita** (2026-12-12,
    pedido do usuário: quase espelhado do lugar antigo); com mais, a esquerda também (a
    direita pega o ímpar). Só com post-it à direita, a frase ocupa também a sobra da
    esquerda (`quoteText.rightOnly`). Até 4; mais = 3 + "+N" (à esquerda), que abre a lista
    do dia. **Colados à mão (2026-12-12, pedido do usuário):** sempre com o **lado direito
    mais baixo** (ângulo entre `sticker.tiltMin` e `tiltMax`), e ângulo e lugar
    (±`jitterX`/`jitterY`) sorteados por evento e por dia (`AllDayStickers.rand01`, FNV
    sobre "sticker.<dia>.<id>"): o mesmo evento muda de um dia para outro, mas não pula ao
    redesenhar. Antes a inclinação era uma tabela fixa pela posição, com o 1º pendendo para
    a esquerda. Cor da agenda clareada; feriado em verde-água
    (`calendar.weekendColor`). Ordem: feriado, comuns (pelo início), datas comemorativas.
    Vários dias: "até DD/MM". A página fica inteira (4 colunas);
  - **feriados (2026-12-12, pedido do usuário)**: agenda de feriados do Google (id termina
    em `#holiday@group.v.calendar.google.com`) = sem configuração; a descrição diz
    "Feriado" ou "Data comemorativa" (`gcal.holiday_kind`, coluna `gcal_events.holiday`
    1/2, migração 8). Só os feriados ganham o rabisco do fim de semana no calendário
    (campo `holiday` das células, `repo.gcal_holidays`); datas comemorativas só no dia;
  - repetições: as instâncias que o Google calcula (`singleEvents=true`);
  - não viram pendentes; nas "Próximas" só no modo "todas" (uma vez por repetição), só das
    agendas com "nas próximas" (`gcal_calendars.in_upcoming`, padrão ligado; GooglePage e
    `google-proximas`) e nunca datas comemorativas; o aviso antes da tarefa vale (horário
    real, `moment`); não contam como "por fazer".
  **Prazo das "Próximas" (2026-12-12, pedido do usuário):** bilhete cheio de coisa distante
  (os feriados do semestre) ensina o olho a ignorá-lo. Preferência `upcomingDays` (15/30/60/
  90/sem limite; padrão 30) vale para tudo no bilhete (tarefas e Google); CLI `proximas
  --dias`.
  Ficam de fora: cancelados, convites recusados, `workingLocation`. Janela: 60 dias atrás,
  400 à frente, a cada 15 min (ciclo lento). Login: loopback 127.0.0.1 + PKCE, escopos
  `calendar.readonly` + `calendar.app.created`; cada usuário cria o próprio cliente "App para
  computador" no Google Cloud (o **mesmo JSON** nos dois computadores) e **publica em
  Produção** (em Teste a autorização vence em 7 dias; o usuário está em Teste por ora, com a
  conta como usuária de teste). Arquivos em `paths.config_dir()` (`google_client.json`,
  `google_token.json`, 0600). Escrever num id `g:…` dá erro "só leitura" no service.
  Preferências: aba "Sincronização" = `GooglePage.qml` (estado da mão dupla, juntar/
  descartar, reconectar, cancelar). CLI: `google`, `google-escolher`, `google-sincronizar
  [--dados juntar|descartar]` (também no MCP), `google-cliente`, `google-conectar`,
  `google-desconectar` (só CLI: `Command.mcp=False`). Testes: `tests/test_rrule.py` (dias da
  agenda × expansor RRULE independente) e `tests/test_gtwoway.py` (dois computadores e um
  "celular" sobre `tests/fakegoogle.py`).
- **Distribuição: 1.0.0-beta.1 (2026-12-12, pedido do usuário); versão atual 1.3.0
  (2026-12-16; com instalador do Windows e AppImage no release).** Nome **Agenda
  Insistente**, versão em `agenda/__init__.py` (`__version__`, também `--version` no app e
  na CLI e no `serverInfo` do MCP); git local desde então, repositório **privado**
  `LeonardoJoordan/agenda-insistente` até a validação no Windows; **GPL-3.0-only** no padrão
  do fornax-forge (LICENSE, NOTICE, AUTHORS, TRADEMARKS, SECURITY, docs/THIRD_PARTY_LICENSES,
  docs/PRIVACIDADE). Decisões:
  - **Google para todos:** o cliente OAuth do projeto vai **no pacote**
    (`agenda/google_client.json`, **fora do git**; `gcal.bundled_client_path`,
    `AGENDA_GOOGLE_CLIENT` troca o caminho e vazio desliga, os testes usam isso). O cliente
    próprio do usuário (pasta de configuração) tem prioridade (`client_source` "own" /
    "bundled"); na GooglePage o passo do cliente some e vira "avançado: usar um cliente OAuth
    próprio…". Falta o usuário publicar o app em Produção e, para distribuir, pedir a
    verificação (`docs/GOOGLE_PRODUCAO.md`): sem ela, tela de app não verificado e limite
    de 100 usuários novos na vida do projeto.
  - **Demonstração isolada:** `config_dir(demo=True)` = subpasta `demo`, sem a autorização da
    conta real (antes o `--demo` usava o token do banco verdadeiro).
  - **Pastas renomeadas** `AgendaPrototipo` → `AgendaInsistente` (`paths.ORG`).
    `paths.migrate_legacy` copia (não move) banco (API de backup do SQLite), token e
    `Agenda.conf`, uma vez: enquanto não houver `migrado-de-AgendaPrototipo.txt` e o banco
    novo estiver ausente ou vazio (um banco vazio criado antes, por foto ou CLI, não
    bloqueia). O app pede para a versão antiga fechar pelo canal local (prefixo
    `agenda-prototipo`) antes de copiar; a CLI se recusa enquanto ela estiver aberta; o
    `--snapshot` não migra. Registro do Windows não é copiado (o protótipo não rodou lá).
  - **Registro e erros** (`agenda/logs.py`): `logs/agenda.log` e `agendactl.log` (1 MB × 3),
    `erro-<data>.txt` por erro não tratado (sys/threading excepthook; o PySide passa os
    erros de slot pelo excepthook e o app continua), `queda-nativa-<programa>.log`
    (faulthandler) vira relatório na abertura seguinte; mensagens do Qt/QML no registro.
    **Sem títulos de tarefas, tokens ou e-mail no arquivo**: o que tem dado pessoal vai em
    `log.debug` (só no terminal com `--verbose`). CLI e MCP: só no arquivo.
  - **Aba "Sobre"** (5ª aba; `agenda/about.py`, objeto `about`): versão, GitHub, licença,
    "Feito com" (Qt/PySide6 LGPL, Python, fontes OFL, tzdata), privacidade, "copiar as
    informações" (versão + sistema + último relatório) e "abrir a pasta dos registros".
    Para caber, `folder.tabPad` 24 → 14. Mantido o nome "Preferências".
  - **Segurança** (revisão de 2026-12-12): todo `Text` do QML tem `textFormat:
    Text.PlainText` (**regra para texto novo**: o padrão do Qt 6 é AutoText, e um título do
    Google com HTML viraria rich text, inclusive `<img>` remoto); pastas do app 0700
    (`paths.private_dir`); canal local em `XDG_RUNTIME_DIR` no Linux (no `/tmp` outro usuário
    poderia ocupar o nome). Conferido sem achado: SQL só com colunas de listas fixas e
    valores por parâmetro; subprocessos com lista de argumentos; OAuth com PKCE, `state` e
    127.0.0.1; token 0600; `about.openUrl` só https e `openLicense` só dentro do projeto.
  - Dependência: **PySide6-Essentials** (sem os Addons, como o fornax-forge); tudo o que o
    app usa, inclusive `QtQuick.Dialogs`, está nele (não testado num venv limpo).
  - **Pacotes (2026-12-12, pedido do usuário: "no Windows só compilar e testar, sem mexer
    no código").** `build.py` (Nuitka 4.0.7, venv limpo `.venv-build` com
    `requirements-build.txt`; recusa PySide6 completo/Addons e falta do
    `google_client.json`, salvo `--sem-google`) → `build/main.dist` → Windows: Inno Setup
    (`packaging/windows/agenda-insistente.iss`, **por usuário**, sem administrador, AppId
    fixo `39775DF0-…`; fecha o app com `--sair`; desinstalar pergunta se apaga os dados,
    desmarcado) / Linux: AppImage (`packaging/linux/build_appimage.sh`, AppRun **sem**
    `LD_LIBRARY_PATH`/`QT_PLUGIN_PATH` para não vazar ao navegador). Passo a passo em
    `docs/COMPILAR.md`. O executável também é a CLI: `AgendaInsistente ctl …`
    (`main.run`); no Windows, `agendactl.cmd` na pasta (o .exe é de janela, console
    `attach`). Abrir de fora (`agendactl mostrar`, início automático) usa
    `autostart.app_command()`: AppImage (`$APPIMAGE`) → executável compilado → python +
    main.py. O PySide6 6.11 traz `Qt.labs.assetdownloader` só estático (.a/.prl/.o) e o
    Nuitka para nele: `build.py` apaga a pasta do venv de compilação.
  - **Início com o sistema** (`agenda/autostart.py`, objeto `autostart`, caixa em
    Preferências → Lembretes; escondida em `--demo`/`--db`/foto). Windows: valor
    "Agenda Insistente" em `HKCU\…\Run` (o instalador grava o mesmo, marcado, só na 1ª
    instalação; numa atualização vale o que o usuário escolheu). Linux:
    `~/.config/autostart/agenda-insistente.desktop`, desligado por padrão; o caminho só é
    reescrito rodando do AppImage (rodando do código não mexe).
  - **Ícone:** logo do usuário (feito no ChatGPT) em `assets/icons/`
    (`tools/make_icons.py` gera 512/256/.ico a partir de `agenda-insistente-fonte.png`);
    janela, bandeja (o desenho antigo ficou como reserva), instalador. No X11 o WM_CLASS
    é `Agenda` (nome do app no Qt), por isso `StartupWMClass=Agenda`.
  - **Flatpak: recomendação minha de não fazer** (a confirmar com o usuário): o sandbox esconde os processos e os
    `.desktop` do sistema ("programas com prioridade"), e a janela por cima/pop-up depende
    de X11. Linux: AppImage e/ou .deb.
- **MCP e linha de comando (2026-12-12, pedido do usuário: "tudo que o humano pode fazer, uma
  IA também").** Um catálogo só (`agenda/commands.py`) gera os subcomandos do `agendactl` e as
  ferramentas MCP; **comando novo entra lá, não em dois lugares.** As regras de gravação
  saíram do controller para `agenda/service.py`, que a tela, a CLI e o MCP usam: a mesma
  validação nos três. O MCP foi feito à mão (sem o pacote `mcp`, para não puxar dependências
  num app que vai ser empacotado). A CLI grava direto no SQLite (WAL, busy_timeout) e avisa o
  app aberto por `ipc` ("refresh"); o `watch` cobre o resto. Com `--json`, erros saem como
  JSON no stdout, com código 1. Fora da CLI: arrastar, lupa, escala pelo canto (a escala tem
  `janela --escala`). O vigia de 3 s é a única coisa que acorda o app parado (uma consulta
  `PRAGMA data_version` e um `stat`; custo não medido no T480).

## Como rodar

Ambiente virtual em `.venv/` (Python 3.13.11 do pyenv; PySide6 fixado em `requirements.txt`).
Use `.venv/bin/python` nos comandos abaixo, ou ative com `source .venv/bin/activate`.

```bash
python3 main.py --demo        # banco de demonstração com dados de exemplo
python3 main.py               # banco real
python3 main.py --demo --bench      # tempo até o 1º quadro + memória
python3 main.py --demo --software   # sem GPU
python3 -m unittest discover -s tests   # layout, service, CLI e MCP (banco e AGENDA_HOME temporários)
./agendactl -h                          # linha de comando; ./agendactl mcp = servidor MCP
.venv-build/bin/python build.py [--sem-pacote]   # pacote do sistema atual (docs/COMPILAR.md)
python3 main.py --snapshot /caminho/shot.png --scale 1.0 [--show-mask] [--date AAAA-MM-DD] [--font-size 12-24] [--settings [aba|apps|google]] [--clock HH:MM] [--note cutucada|nunca|desligar|ficha|menu]   # renderiza sem tela e sai
```

- Bancos de dados: `~/.local/share/AgendaInsistente/Agenda/` (até a beta.1, `AgendaPrototipo`).
- Preferências (posição, escala, topo e grupo `prefs`): `~/.config/AgendaInsistente/Agenda.conf`.
- Registros: `~/.local/share/AgendaInsistente/Agenda/logs/` (`agenda.log`, `erro-*.txt`).
- Lembretes: o app registra "lembrete: a agenda apareceu"; o motivo (com títulos) só com `--verbose`.
- Testes e fotos que não devem tocar nos dados reais: **`AGENDA_HOME=<pasta temporária>`**
  (`paths.location`: banco, configuração, registros e preferências, estas em `.ini`, tudo
  dentro dela). No Windows é o único jeito: lá o `QStandardPaths` ignora `XDG_*` e o
  `QSettings` grava no registro. Em 2026-12-12 os testes da CLI, sem isso, gravaram
  `upcomingMode` no registro real e leram o token do Google de verdade. Uma foto nas pastas
  reais cria banco novo (a migração tolera banco vazio).
- Para conferir mudanças visuais, use `--snapshot` e veja o PNG. Não abra a janela real na
  tela do usuário sem necessidade.

## Arquitetura

```
main.py                     inicialização, registro (logs), migração das pastas e flags de teste
agenda/__init__.py          __version__, APP_NAME, HOMEPAGE, AUTHOR
agenda/logs.py              registro em arquivo, relatórios de erro, faulthandler, mensagens do Qt
agenda/about.py             About (objeto `about` da aba Sobre): versão, terceiros, copiar informações
agenda/data.py              SQLite: migrações (PRAGMA user_version), Repository, seed_demo
agenda/quotes.py            DailyQuotes: frase do dia a partir de data/frases.json
agenda/prefs.py             Preferences: preferências do usuário (QSettings "prefs"), DEFAULTS
agenda/reminders.py         Reminders: quando a agenda pula na tela (pendências, aviso, bloqueio, cutucada)
agenda/nudges.py            Nudges (frase da cutucada, data/cutucadas.json), Sulks (objeto `sulks`:
                            birras do NeverAsk, data/birras.json)
agenda/uninstall.py         Uninstaller (objeto `uninstaller`): desinstalador do Windows / apagar o AppImage
agenda/blockers.py          tela cheia e programas abertos que impedem o pop-up
agenda/apps.py              AppCatalog (programas instalados/abertos, seleção) e AppIconProvider
agenda/layout.py            page_minute, layout_day (linhas, blocos, colunas, +N), parse_time_prefix
agenda/paths.py             ROOT, setup_identity() (org/app do QSettings), default_db_path(demo),
                            config_dir(demo) (credenciais do Google), private_dir (0700),
                            migration_pending/migrate_legacy (AgendaPrototipo → AgendaInsistente)
agenda/service.py           AgendaService (regras sem Qt, usadas pela tela, CLI e MCP), parse_date,
                            parse_clock, task_view, AgendaError; séries: day_items, overdue_items,
                            upcoming_items, set_repeat, scope="following" (_split_at)
agenda/recurrence.py        normalize, occurrences, describe: em que dias uma série acontece
agenda/gcal.py              Google Agenda sem Qt: GoogleAuth (loopback+PKCE, token 0600),
                            GoogleCalendarApi (leitura e escrita), task_slot, sync (só leitura),
                            sync_lock, normalize_event, pages_of/place_on_page, status/two_way_state
agenda/gtwoway.py           mão dupla: TwoWay (start/pull/push), cycle (o ciclo inteiro), NeedsChoice
agenda/rrule.py             regra da agenda ↔ RRULE (to_rrule, from_rrule, parse_exdates)
agenda/gsync.py             GoogleSync (QObject `google`): estado, ciclos de 2/15 min e envio
                            depois de gravar, numa thread; resolveChoice, cancelConnect
agenda/links.py             find_links, safe_url: endereços da web nos textos
agenda/commands.py          COMMANDS: catálogo único (Param/Command) → subcomandos da CLI e
                            ferramentas MCP; Context (svc/prefs preguiçosos, resolve id/prefixo)
agenda/cli.py               agendactl: argparse gerado de COMMANDS, --db/--demo/--json, "mcp"
agenda/mcp_server.py        MCP à mão: JSON-RPC 2.0 por stdio, uma mensagem por linha
agenda/ipc.py               QLocalServer/QLocalSocket por banco: status, refresh, show, hide,
                            quit, window; instância única
agenda/watch.py             ExternalWatch: PRAGMA data_version e mtime do Agenda.conf a cada 3 s
agendactl, agendactl.cmd    lançadores (python do .venv, PYTHONPATH = projeto)
agenda/controller.py        AgendaController + SlotsModel: estado e regras expostos ao QML;
                            `blocks` (eventos longos), setItemTitle/setDone/setImportant por id
agenda/autostart.py         início com o sistema (Run/XDG autostart), app_command()
build.py, packaging/        compilação (Nuitka) e pacotes: Inno Setup, AppImage
agenda/shell.py             WindowShell: escala, posição, máscara (QWindow.setMask), menu, bandeja,
                            quitApp/hideToTray/minimizeApp, popUp/popupActive (lembretes)
agenda/paperkit/ink.py      geometria à mão: seed_of, noise1/fbm1, wobble_line, ink_path,
                            rough_rect, sheet_outline, hand_ellipse
agenda/paperkit/items.py    QQuickPaintedItem registrados como `import PaperKit`:
                            PaperSheet, SpiralBinding, Tape, RuledLines, RoughGrid, InkStrike,
                            InkBox, InkStar, InkCorners (seleção), HandCircle, Highlight, Ribbon, InkGlyph, InkArrow,
                            StickyFlag (marcador das pendentes), Scribble (fim de semana e
                            feriado), StickyNote (post-it de dia inteiro); MarkerFrame (moldura da ficha destacada); NowStroke (hora atual); MarkerScrub (duas passadas de marca-texto);
                            InkGlyph "repeat" = ↻; FolderTabs (abas das preferências)
agenda/paperkit/theme.py    carrega theme/*.json e as fontes de fonts/
theme/default.json          tokens: paleta, fontes, traço, sombra, grão, layout
qml/Main.qml                janela transparente, canvas escalado, máscara, atalhos
qml/DailyPage.qml, TaskLine.qml, LineEntry.qml, TaskEditor.qml, BlockCard.qml, CalendarNote.qml, UpcomingNote.qml,
qml/SettingsPage.qml (preferências, na própria folha; engrenagem em DailyPage),
qml/AppPicker.qml (lista de programas com prioridade, aberta pelas preferências),
qml/TaskCard.qml (ficha da tarefa, por cima das Próximas), TaskMenu.qml (botão direito),
qml/MiniMonth.qml (escolher uma data num post-it), TimeField.qml (horário ajustável),
qml/PendingNote.qml (pendentes de dias anteriores: concluir, excluir, reagendar, em massa),
qml/TimeRange.qml ("início – fim" ajustável), TimeEditor.qml (ajuste no lugar, ao clicar no horário),
qml/EraseAsk.qml ("Apagar esta tarefa?": ficha, botão direito, Delete),
qml/NudgeNote.qml (cutucada "Psiu!"), NeverAsk.qml ("Quer mesmo que eu pare de te lembrar?" / desinstalar),
qml/TaskDrag.qml (arrastar tarefa: outro horário na folha, outro dia no calendário),
qml/PostItJitter.qml (lugar e ângulo sorteados a cada abertura de um post-it),
qml/HoverTip.qml (dica ao parar o mouse; uma por janela), TipHover.qml (liga um ícone à dica),
qml/PageHeader.qml, SettingsHeader.qml, SettingsSection.qml (cabeçalhos, desenho do usuário),
qml/RepeatNote.qml (post-it "Repetir"), NumberField.qml (‹ N ›), ScopeAsk.qml ("só este dia / este e os próximos"),
qml/GooglePage.qml (Google Agenda: arquivo do cliente, conta, agendas; aberta pelas preferências),
qml/AllDayStickers.qml (eventos de dia inteiro como post-its no cabeçalho; "+N" com a lista),
qml/SheetGrip.qml (arrastar/menu), WindowControls.qml (– e ×)
```

Regras:

- `paperkit` não conhece tarefas. `controller` não conhece desenho. O QML não acessa SQL.
- **Cores, espessuras, rugosidade, sombra e tamanhos ficam em `theme/default.json`.**
  Não colocar valores fixos novos espalhados pelo código.
- `SlotsModel.set_rows` emite `dataChanged` só nas linhas alteradas. Isso preserva o foco dos
  campos de texto; não trocar por reset do modelo.
- Cada componente desenhado tem `seedKey` estável (ex.: `"slot." + data + "." + índice`).
- A máscara (`maskMargins` em cada folha) recorta também o desenho. Ela precisa incluir a
  sombra, a espiral e as fitas.
- **Datas:** `date` é a data local `YYYY-MM-DD` e `start_time` é `HH:MM`.
  A página é o dia do calendário (00:00–24:00); "00:00" como fim = meia-noite (1440).
- **Dados:** UUID, `updated_at` e `deleted_at` (exclusão lógica). Isso prepara uma futura sincronização.
- **Texto no QML:** todo `Text` novo leva `textFormat: Text.PlainText` (dados do Google não
  podem virar HTML).
- **Registro:** nada de título de tarefa, token ou e-mail em `log.info`/`warning`; isso vai
  em `log.debug`.

## Estado atual

- Protótipo funcionando no Mint 22.3 (X11) do desktop. A janela tem profundidade 32 (transparente),
  e o recorte X11 está aplicado.
- Medido no desktop (GPU NVIDIA):

  | Modo | 1º quadro | Memória | CPU parada |
  |------|-----------|---------|------------|
  | GPU | ~0,8 s | ~222 MB | 0 |
  | `--software` | ~0,46 s | ~133 MB | 0 |

  O renderizador por software pode virar o padrão; isso depende de confirmação no T480.
  Depois da otimização de 2026-12-12 (medido na tela virtual, mesmo roteiro): 1º quadro
  ~0,86 → ~0,48 s, pintura ao abrir ~0,49 → ~0,1 s, trocar de dia ~0,23–0,34 → 0,03–0,07 s,
  mudar a escala ~0,5 → ~0,1 s. A tabela acima não foi medida de novo.
  Com pendências, a etiqueta animada tira a CPU do zero (~0,85 s de animação a cada 6,5 s;
  só transformação, sem repintar a textura na GPU). Custo não medido, principalmente em
  `--software` e no T480.
- Ainda **não verificado**:
  - clique passando pelo vão entre as folhas;
  - teclas mortas e acentos ao digitar;
  - escala do sistema em 125% e 150%;
  - ThinkPad T480 (sem GPU dedicada);
  - Windows 11 (inclusive a detecção de tela cheia por SHQueryUserNotificationState);
  - **repetição com mouse e teclado de verdade** (só simulados) e com meses de uso: o custo de
    calcular as pendentes de séries diárias antigas não foi medido;
  - **canal local com a janela real**: `mostrar`/`esconder`/`janela`, a instância única e o
    vigia foram testados só na tela virtual (lá não há bandeja, então `esconder` minimiza);
  - o `agendactl.cmd`, o canal local e o MCP no Windows;
  - **Google Agenda com conta real**: o usuário conectou e sincronizou a leitura (mão única,
    modo Teste). A **mão dupla inteira** foi testada só com o Google falso
    (`tests/fakegoogle.py`, escrito por mim a partir da documentação). Falta confirmar no
    Google de verdade: se o consentimento aceita `calendar.app.created` sem mexer em "Acesso a
    dados"; se o 2º computador enxerga a agenda própria com o mesmo cliente; patch de
    `extendedProperties`; se o PUT sem `colorId` tira a cor; se mexer numa instância muda o
    etag da repetição (eco); ids de instância e `originalStartTime` como o falso supõe; WKST
    deslocado aceito; a cópia do banco; o custo da 1ª conexão com séries antigas (2 consultas
    por dia mexido). Também: se o `FileDialog` aparece na frente da janela "sempre por cima"
    e se a autorização dura além de 7 dias em Produção;
  - **o pop-up na tela real**: testado só numa tela virtual (offscreen). Falta ver se o Cinnamon
    deixa a janela vir para frente e ficar por cima com prevenção de roubo de foco, e se
    alternar "por cima" com a janela visível não pisca. Botão "Simular um aviso" nas preferências.

  - **1.0.0-beta.1:** a migração das pastas com os dados reais (testada só com cópia em
    XDG temporário); o PySide6-Essentials num venv limpo; o cliente embutido com outra conta
    Google (depende de o app estar em Produção); a aba Sobre abrindo arquivos e a pasta no
    Windows; os caminhos do Windows. **Pacotes:** o build do Linux (Nuitka + AppImage) foi
    testado aqui; o `build.py` no Windows, o `.iss` (nunca compilado: escrito sem o Inno
    Setup à mão), o `agendactl.cmd`/MCP com o .exe de janela e o valor Run **não foram
    testados**.

  O roteiro de testes está em `docs/ROTEIRO_DE_TESTES.md`.

## Próximos passos sugeridos

1. Rodar o roteiro de testes no T480 e no Windows e decidir entre GPU e software como padrão.
2. Ajustes visuais pedidos pelo usuário (espiral, tamanhos, cores).
3. Definir a próxima leva de funções: desfazer, horário de silêncio dos lembretes.
4. Compilar e testar o instalador no Windows (`docs/COMPILAR.md`); publicar a versão
   (GitHub Releases) com o instalador e o AppImage.
5. Google: verificação dos escopos (Search Console do redirecionando.com.br, vídeo).

## Ambiente do usuário

- **Desktop principal:** Linux Mint 22.3 (Cinnamon, X11), GPU NVIDIA, monitor ultrawide.
  Python 3.13 via pyenv, PySide6 6.11.
- **Também usa:** Windows 11 e um ThinkPad T480 (GPU integrada Intel).
- **Projetos irmãos** em `~/Desenvolvimento`: fornax-forge e greycard.
