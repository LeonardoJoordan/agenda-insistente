import QtQuick
import PaperKit

// Evento de mais de meia hora: bloco desenhado à mão sobre a pauta, do minuto
// do início ao minuto do fim. Título maior e o intervalo menor embaixo; em
// blocos baixos (menos de uma hora), o intervalo vai na frente do título,
// como nas tarefas de linha ("☐ 11:00–11:45 Ligação").
//
// Mover: arrastar o bloco por qualquer parte fora da caixa e dos ícones (o título também,
// fora da edição). Solto num dia do calendário, muda a data (TaskDrag.qml).
// Um clique seleciona o bloco; dois (ou Enter) editam o título.
// Esticar/encolher: a borda de cima muda o início; a de baixo, o fim.
// Os dois andam de agenda.snapMinutes em snapMinutes; encolher até 30 min ou
// menos devolve a tarefa à linha. Digitar um horário no começo do título também
// move o bloco ("15:00 Reunião" mantém a duração; "15:00-16:00 Reunião" troca as pontas).
Item {
    id: card
    required property var block
    property real pxPerMin: 1        // altura de um minuto na página
    property real originY: 0         // y do minuto 0 (00:00) no item pai (pode ficar acima da folha)

    // "+" ao lado do bloco: abre espaço à esquerda para escrever outra tarefa
    signal splitRequested()
    // lupa depois do "…": mostrar o título inteiro num post-it
    signal zoomRequested()
    // clicou (sem arrastar) no horário: abrir o ajuste de horário em cima dele
    signal timeClicked(var anchor, string scope)
    // ↻: abrir o post-it "Repetir"
    signal repeatRequested()

    // Evento que repete: antes de editar (título, ✱, horário, arrastar), a pergunta
    // "só este dia / este e os próximos" (ScopeAsk). A resposta vale até sair da edição.
    property string scope: ""
    // Evento do Google Agenda: só leitura (mão única). Sem arrastar, esticar, ✱ ou ↻;
    // ponto na cor da agenda no lugar da caixa; clicar abre o post-it.
    readonly property bool locked: !!block.readonly
    function needScope(anchor, then, cancel) {
        if (!card.block.recurring) { then("day"); return }
        if (card.scope !== "") { then(card.scope); return }
        scopeAsk.ask(anchor || input, then, cancel)
    }

    readonly property bool selected: agendaPage.selectedId === block.itemId
    function startEdit(at) {
        needScope(input, function(sc) {
            card.scope = sc
            input.forceActiveFocus()
            input.cursorPosition = at === undefined ? input.text.length : at
        })
    }
    // atalhos do bloco selecionado (DailyPage) e do que está em edição
    function act(what) {
        if (locked) return
        if (what === "edit") { startEdit(); return }
        if (what === "erase") { askErase(); return }
        commitNow()
        var id = block.itemId, dn = !block.done, imp = !block.important
        if (what === "done") later(function() { agenda.setDone(id, dn) })
        else if (what === "important")
            needScope(input, function(sc) { card.later(function() { agenda.setImportant(id, imp, sc) }) })
    }

    readonly property real pad: theme.layout.blockPad
    readonly property real padY: theme.layout.blockPadY
    // Horário embaixo só se título + horário couberem com folga; senão vai na
    // frente do título (um bloco de 1 h já não comporta as duas linhas).
    readonly property bool compact: height < input.implicitHeight + timeText.implicitHeight
                                             + 2 * padY - 9
    readonly property bool hasText: input.text.length > 0
    // título que não cabe: fora da edição termina em "…" seguido da lupa
    readonly property bool truncated: hasText && !input.activeFocus && input.contentWidth > input.width
    readonly property real textW: truncated ? shownText.contentWidth
                                            : Math.min(input.contentWidth, input.width)

    // durante o arrasto o bloco mostra a prévia; ao soltar, o controller grava
    property bool dragging: false
    property int previewStart: block.start
    property int previewEnd: block.end
    readonly property int shownStart: dragging ? previewStart : block.start
    readonly property int shownEnd: dragging ? previewEnd : block.end

    y: originY + shownStart * pxPerMin
    height: (shownEnd - shownStart) * pxPerMin
    z: dragging ? 10 : (hover.hovered || topEdge.active || bottomEdge.active || selected ? 1 : 0)
    opacity: away ? theme.drag.dimOpacity : block.done ? theme.block.doneOpacity : 1

    function clock(m) {
        var t = m % 1440
        var h = Math.floor(t / 60), mm = t % 60
        return (h < 10 ? "0" : "") + h + ":" + (mm < 10 ? "0" : "") + mm
    }
    function snap(m) { return Math.round(m / agenda.snapMinutes) * agenda.snapMinutes }
    // Qualquer gravação recria a lista de blocos (e este item): roda depois do
    // tratador atual, nunca dentro dele.
    function later(fn) { Qt.callLater(fn) }
    function commitNow() {
        if (input.text === card.block.title) return
        var id = card.block.itemId, t = input.text, sc = card.scope || "day"
        later(function() { agenda.setItemTitle(id, t, sc) })
    }
    function finishDrag() {
        var id = card.block.itemId, s = previewStart, e = previewEnd
        if (s === block.start && e === block.end) { dragging = false; return }
        // fica na prévia até ser recriado; descartar a pergunta desfaz o arrasto
        needScope(card, function(sc) { later(function() { agenda.setItemTimes(id, s, e, sc) }) },
                  function() { card.dragging = false })
    }
    // ---- arrastar o bloco inteiro (TaskDrag): na folha ele mesmo anda, de 5 em 5 min;
    // fora dela fica clarinho no lugar e a tirinha de papel vai até o calendário
    property bool away: false
    function dragInfo() {
        return { itemId: block.itemId, title: block.title, timeLabel: block.timeLabel, line: false,
                 recurring: !!block.recurring }
    }
    function dragUpdate(dy, over) {
        away = !over
        dragging = over && !block.off       // cortado na faixa do dia: só muda de data
        if (!dragging) return
        var dur = block.end - block.start
        previewStart = Math.max(agenda.viewStart,
                                Math.min(agenda.viewEnd - dur, block.start + snap(dy / pxPerMin)))
        previewEnd = previewStart + dur
    }
    function dragChanged() { return dragging && previewStart !== block.start }
    function dragCommit() {
        var id = block.itemId, s = previewStart, e = previewEnd
        // fica na prévia até ser recriado; descartar a pergunta desfaz o arrasto
        needScope(card, function(sc) { taskDrag.clear(); later(function() { agenda.setItemTimes(id, s, e, sc) }) },
                  function() { taskDrag.cancel() })
    }
    function dragEnd() { dragging = false; away = false }
    Component.onDestruction: if (taskDrag) taskDrag.sourceGone(card)

    function pageY(area, mouse) { return card.parent.mapFromItem(area, mouse.x, mouse.y).y }

    HoverHandler { id: hover }

    InkBlock {
        anchors.fill: parent
        anchors.margins: -1.5     // o traço cai 1 px para dentro do horário exato
        // importante: marca-texto por dentro do contorno (e no título), fundo de papel
        markerColor: card.block.important ? prefs.markerColor : ""
        seedKey: "block." + agenda.selectedDate + "." + card.block.itemId
    }

    InkCorners {
        visible: card.selected && !card.dragging && !card.away
        anchors.fill: parent
        anchors.margins: -theme.select.blockOut
        seedKey: "block." + card.block.itemId + ".select"
    }

    // Arrastar para mover (fica por baixo do título, da caixa e da ✱).
    // Sem arrastar: um clique seleciona, dois põem o cursor no título.
    MouseArea {
        id: moveArea
        anchors.fill: parent
        preventStealing: true
        cursorShape: card.locked ? Qt.PointingHandCursor
                                 : pressed && taskDrag.dragging ? taskDrag.cursor : Qt.OpenHandCursor
        property real pressY: 0
        property bool moved: false
        property bool twice: false
        onDoubleClicked: twice = true          // age ao soltar: o 2º clique ainda pode arrastar
        onPressed: (mouse) => {
            moved = false; twice = false
            pressY = card.pageY(moveArea, mouse)
            if (!card.locked) taskDrag.press(moveArea, mouse, card)
        }
        onPositionChanged: (mouse) => {
            if (!card.locked) { taskDrag.move(moveArea, mouse); return }
            // só leitura: não move; arrastar também não abre
            if (Math.abs(card.pageY(moveArea, mouse) - pressY) >= Qt.styleHints.startDragDistance) moved = true
        }
        onReleased: (mouse) => {
            if (card.locked) { if (!moved) card.zoomRequested(); return }
            if (taskDrag.release()) return
            // clique no horário abre o ajuste; arrastar por ele continua movendo o bloco
            var q = moveArea.mapToItem(timeText, mouse.x, mouse.y)
            if (timeText.contains(Qt.point(q.x, q.y))) {
                card.commitNow()
                card.needScope(timeText, function(sc) { card.timeClicked(timeText, sc) })
            } else if (twice) card.startEdit()
            else agendaPage.selectTask(card.block.itemId)
        }
        onCanceled: if (!card.locked) taskDrag.cancel()
    }

    // "+" fora do bloco, espelhando a caixa, junto da hora. Some quando o bloco
    // recua para a metade direita; clicar fora das linhas liberadas o traz de volta.
    InkGlyph {
        id: splitGlyph
        glyph: "plus"
        visible: card.block.canSplit
        width: theme.layout.splitSize; height: theme.layout.splitSize
        x: -width - theme.layout.splitGap
        y: box.y + box.height * 0.57 - height / 2
        tone: splitArea.containsMouse ? "ink" : "inkMuted"
        seedKey: "block." + card.block.itemId + ".split"
        TipHover { tip: "Outra tarefa neste horário" }
        MouseArea {
            id: splitArea
            objectName: "splitArea"
            anchors.fill: parent
            anchors.margins: -3
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: { card.commitNow(); card.splitRequested() }
        }
    }

    InkBox {
        id: box
        objectName: "doneBox"
        x: card.pad
        width: theme.layout.boxSize; height: theme.layout.boxSize
        y: input.y + input.baselineOffset - height + theme.layout.baselineInset - 2
        visible: !card.locked
        checked: card.block.done
        tone: boxTip.hovered ? "ink" : "inkMuted"
        seedKey: "block." + card.block.itemId + ".box"
        TapHandler {
            onTapped: {
                card.commitNow()
                var id = card.block.itemId, v = !card.block.done
                card.later(function() { agenda.setDone(id, v) })
            }
        }
        TipHover { id: boxTip; tip: card.block.done ? "Desmarcar como concluída" : "Marcar como concluída" }
    }

    InkGlyph {
        glyph: "dot"
        visible: card.locked
        width: theme.google.dotSize; height: theme.google.dotSize
        x: box.x + (box.width - width) / 2
        y: box.y + (box.height - height) / 2 + 1
        customColor: card.block.color || theme.google.dotFallback
        seedKey: "block." + card.block.itemId + ".dot"
    }

    InkMarker {     // marca-texto no título, sob a tinta
        visible: card.block.important && card.hasText
        x: input.x - 3
        width: card.textW + 6
        height: Math.round(theme.layout.blockTitleSize * 0.95)
        y: input.y + input.baselineOffset - height + Math.round(theme.layout.blockTitleSize * 0.2)
        customColor: prefs.markerColor
        seedKey: "block." + card.block.itemId + ".marker"
    }

    TextInput {
        id: input
        readonly property real maxWidth: card.width - x - card.pad - star.width - 4
               - repeatTool.width - 2 - eraser.width - (card.locked ? 0 : theme.erase.iconGap)
               - (extraText.visible ? extraText.implicitWidth + 4 : 0)
        x: box.x + box.width + 6 + (card.compact ? timeText.implicitWidth + 6 : 0)
        y: card.compact ? (card.height - height) / 2 : card.padY - 2
        // só a largura do texto: o resto do bloco fica livre para arrastar
        width: Math.max(20, Math.min(maxWidth, contentWidth + 12))
        text: card.block.title
        font.family: theme.fonts.body
        font.pixelSize: theme.layout.blockTitleSize
        color: card.block.done ? theme.palette.inkMuted : theme.palette.ink
        selectionColor: theme.palette.highlight
        selectedTextColor: theme.palette.ink
        selectByMouse: true
        clip: true
        opacity: card.truncated ? 0 : 1      // o texto cortado aparece em shownText
        // fora da edição mostra o começo do texto (sem rolar até o cursor)
        autoScroll: activeFocus
        maximumLength: 120
        readOnly: card.locked || (!!card.block.recurring && card.scope === "")
        onEditingFinished: card.commitNow()
        onActiveFocusChanged: if (!activeFocus) Qt.callLater(function() { if (!input.activeFocus) card.scope = "" })
        Keys.onEscapePressed: { text = card.block.title; focus = false }
        Keys.onPressed: (event) => {
            if (card.locked) return             // só leitura: nem Ctrl+I/Ctrl+D
            if (!(event.modifiers & Qt.ControlModifier)) {
                if (!input.readOnly) return
                var erase = event.key === Qt.Key_Backspace || event.key === Qt.Key_Delete
                var skip = [Qt.Key_Return, Qt.Key_Enter, Qt.Key_Tab, Qt.Key_Backtab, Qt.Key_Escape]
                if (!erase && (event.text === "" || skip.indexOf(event.key) >= 0)) return
                var typed = erase ? "" : event.text
                event.accepted = true
                card.needScope(input, function(sc) {
                    card.scope = sc
                    input.forceActiveFocus()
                    if (typed) input.insert(input.cursorPosition, typed)
                })
                return
            }
            if (event.key === Qt.Key_I) { card.act("important"); event.accepted = true }
            else if (event.key === Qt.Key_Delete) { card.act("erase"); event.accepted = true }
            else if (event.key === Qt.Key_D) { card.act("done"); event.accepted = true }
        }
    }

    // Só leitura: clicar no título abre o post-it (quando, de qual agenda, onde).
    MouseArea {
        objectName: "lockGuard"
        anchors.fill: input
        enabled: card.locked
        visible: enabled
        cursorShape: Qt.PointingHandCursor
        onClicked: card.zoomRequested()
    }

    // Fora da edição, puxar o título também arrasta; um clique seleciona e dois põem o
    // cursor ali (evento que repete: pergunta antes). Em edição, o mouse é do campo.
    MouseArea {
        id: titleArea
        objectName: "titleArea"
        anchors.fill: input
        enabled: !card.locked && (!input.activeFocus || (!!card.block.recurring && card.scope === ""))
        visible: enabled
        preventStealing: true
        cursorShape: pressed && taskDrag.dragging ? taskDrag.cursor : Qt.OpenHandCursor
        property bool twice: false
        onPressed: (mouse) => { twice = false; taskDrag.press(titleArea, mouse, card) }
        onDoubleClicked: twice = true
        onPositionChanged: (mouse) => taskDrag.move(titleArea, mouse)
        onCanceled: taskDrag.cancel()
        onReleased: (mouse) => {
            if (taskDrag.release()) return
            if (twice) card.startEdit(input.positionAt(mouse.x))
            else agendaPage.selectTask(card.block.itemId)
        }
    }

    // Título cortado: "…" no fim e a lupa logo depois; clicar na lupa abre o post-it.
    Text {
        textFormat: Text.PlainText
        id: shownText
        visible: card.truncated
        x: input.x; y: input.y
        width: input.width - loupe.width - 3
        text: input.text
        elide: Text.ElideRight
        font: input.font
        color: input.color
    }
    InkGlyph {
        id: loupe
        objectName: "loupe"
        glyph: "loupe"
        visible: card.truncated
        width: theme.layout.loupeSize; height: theme.layout.loupeSize
        x: shownText.x + shownText.contentWidth + 2
        y: input.y + input.baselineOffset - height + 2
        tone: loupeArea.containsMouse ? "ink" : "inkMuted"
        seedKey: "block." + card.block.itemId + ".loupe"
        TipHover { tip: "Ver o texto inteiro" }
        MouseArea {
            id: loupeArea
            anchors.fill: parent
            anchors.margins: -3
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: card.zoomRequested()
        }
    }

    InkStrike {
        visible: card.block.done && card.hasText
        x: input.x - 3
        width: card.textW + 6
        height: Math.round(theme.layout.blockTitleSize * 0.6)
        y: input.y + input.baselineOffset - height + 2
        seedKey: "block." + card.block.itemId + ".strike"
    }

    // horário fora do lugar (cortado pela faixa do dia, ou evento do Google que passa da meia-noite): marca-texto vermelho
    InkMarker {
        visible: !!card.block.off
        x: timeText.x - 2
        width: timeText.implicitWidth + 4
        height: Math.round(theme.layout.blockTimeSize * 0.95)
        y: timeText.y + timeText.baselineOffset - height + Math.round(theme.layout.blockTimeSize * 0.2)
        customColor: theme.google.offMarker
        seedKey: "block." + card.block.itemId + ".off"
    }

    // "13:00–14:30": embaixo do título ou, em bloco baixo, na frente dele.
    // Durante o arrasto mostra o horário que vai ficar.
    Text {
        textFormat: Text.PlainText
        id: timeText
        x: card.compact ? box.x + box.width + 6 : input.x
        y: card.compact ? input.y + input.baselineOffset - baselineOffset : input.y + input.height - 3
        text: card.dragging ? card.clock(card.previewStart) + "–" + card.clock(card.previewEnd)
                            : card.block.timeLabel
        font.family: theme.fonts.body
        font.pixelSize: theme.layout.blockTimeSize
        color: card.dragging ? theme.palette.accent : theme.palette.inkMuted
    }

    Text {
        textFormat: Text.PlainText
        id: extraText
        visible: card.block.extra > 0
        anchors.right: repeatTool.left
        anchors.rightMargin: 3
        anchors.baseline: input.baseline
        text: "+" + card.block.extra
        font.family: theme.fonts.body
        font.pixelSize: theme.layout.lineTimeSize
        color: theme.palette.accent
    }

    // ↻: sempre à vista no evento que repete; nos outros, com o mouse em cima
    InkGlyph {
        id: repeatTool
        objectName: "repeatTool"
        glyph: "repeat"
        width: card.locked ? 0 : theme.layout.repeatSize; height: theme.layout.repeatSize
        x: star.x - width - (card.locked ? 0 : 2)
        y: input.y + input.baselineOffset - height + 3
        visible: !card.locked && (!!card.block.recurring || hover.hovered || input.activeFocus || card.selected)
        tone: card.block.recurring || repeatArea.containsMouse ? "ink" : "inkMuted"
        seedKey: "block." + card.block.itemId + ".repeat"
        TipHover {
            tip: card.block.recurring ? "Tarefa recorrente: se repete em intervalos definidos"
                                        + (card.block.repeatText ? " (" + card.block.repeatText + ")" : "")
                                      : "Repetir esta tarefa"
        }
        MouseArea {
            id: repeatArea
            objectName: "repeatArea"
            anchors.fill: parent
            anchors.margins: -3
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: { card.commitNow(); card.repeatRequested() }
        }
    }

    // Borracha: apagar o evento (com confirmação, EraseAsk); depois da ✱, como na linha
    function askErase() {
        card.commitNow()
        eraseAsk.ask(eraser.visible ? eraser : input, card.block.itemId, card.block.title,
                     !!card.block.recurring)
    }
    InkGlyph {
        id: eraser
        objectName: "eraser"
        glyph: "eraser"
        width: card.locked ? 0 : theme.erase.iconSize; height: theme.erase.iconSize
        x: card.width - width - card.pad + 1
        y: input.y + input.baselineOffset - height + 3
        visible: !card.locked && (hover.hovered || input.activeFocus || card.selected)
        tone: eraseArea.containsMouse ? "accent" : "inkFaint"
        seedKey: "block." + card.block.itemId + ".eraser"
        TipHover { tip: "Apagar esta tarefa" }
        MouseArea {
            id: eraseArea
            objectName: "eraseArea"
            anchors.fill: parent
            anchors.margins: -3
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: card.askErase()
        }
    }

    InkStar {
        id: star
        objectName: "star"
        width: card.locked ? 0 : theme.layout.starSize; height: theme.layout.starSize
        x: eraser.x - width - (card.locked ? 0 : theme.erase.iconGap)
        y: input.y + input.baselineOffset - height + 3
        visible: !card.locked && (card.block.important || hover.hovered || input.activeFocus || card.selected)
        active: card.block.important
        hot: starTip.hovered
        seedKey: "block." + card.block.itemId + ".star"
        TapHandler {
            onTapped: {
                card.commitNow()
                var id = card.block.itemId, v = !card.block.important
                card.needScope(star, function(sc) { card.later(function() { agenda.setImportant(id, v, sc) }) })
            }
        }
        TipHover { id: starTip; tip: card.block.important ? "Tirar o destaque" : "Destacar esta tarefa" }
    }

    // Bordas de cima e de baixo: esticar ou encolher. A faixa fica por dentro do
    // bloco, sem sobra: com dois blocos colados, apertar acima da divisa
    // pega o de cima e abaixo pega o de baixo. A alça aparece com o mouse em cima.
    component EdgeGrip: Item {
        id: edge
        property bool atTop: false
        readonly property alias active: area.containsMouse
        width: card.width
        height: theme.layout.gripReach
        y: atTop ? 0 : card.height - height
        visible: !card.locked && !card.block.off
        InkGlyph {
            glyph: "grip"
            width: theme.layout.gripSize; height: theme.layout.gripSize * 0.7
            x: (edge.width - width) / 2
            y: (edge.height - height) / 2
            visible: hover.hovered || topEdge.active || bottomEdge.active || card.dragging || card.selected
            tone: area.pressed && card.dragging ? "accent" : "inkMuted"
            seedKey: "block." + card.block.itemId + (edge.atTop ? ".gripTop" : ".grip")
        }
        MouseArea {
            id: area
            objectName: edge.atTop ? "resizeTop" : "resizeBottom"
            anchors.fill: parent
            hoverEnabled: true
            preventStealing: true
            cursorShape: Qt.SizeVerCursor
            property real pressY: 0
            onPressed: (mouse) => {
                pressY = card.pageY(area, mouse)
                card.previewStart = card.block.start
                card.previewEnd = card.block.end
            }
            onPositionChanged: (mouse) => {
                if (!pressed) return
                var dy = card.pageY(area, mouse) - pressY
                // limite pequeno: apertar na borda já é intenção de esticar, e o
                // passo de 5 min tem só ~3 px
                if (!card.dragging && Math.abs(dy) < 2) return
                card.dragging = true
                var step = agenda.snapMinutes
                if (edge.atTop) {
                    var s = card.snap(card.block.start + dy / card.pxPerMin)
                    card.previewStart = Math.max(agenda.viewStart, Math.min(card.block.end - step, s))
                } else {
                    var e = card.snap(card.block.end + dy / card.pxPerMin)
                    card.previewEnd = Math.max(card.block.start + step, Math.min(agenda.viewEnd, e))
                }
            }
            onReleased: if (card.dragging) card.finishDrag()
            onCanceled: card.dragging = false
        }
    }
    EdgeGrip { id: topEdge; atTop: true }
    EdgeGrip { id: bottomEdge }
}
