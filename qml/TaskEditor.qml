import QtQuick
import PaperKit

// Uma tarefa escrita sobre a pauta: caixa de seleção, texto editável,
// risco quando concluída e a marca de "importante".
Item {
    id: ed
    property string title: ""
    property bool done: false
    property bool important: false
    property string seedKey: ""
    property string timeLabel: ""    // horário na frente do texto ("07:00", "07:15"); clicável
    property int extra: 0            // outras tarefas que começam na mesma linha
    property bool stretchable: false // puxar pela borda de cima ou de baixo estica (vira bloco)
    // Linhas limpas (2026-12-16, pedido do usuário): apagar, repetir e o resto ficam na
    // ficha (TaskCard). Na linha sobram a caixa, o horário e o texto; o ↻ é só sinal e a
    // importante se vê pelo marca-texto.
    property bool selfSync: true     // depois de gravar, volta ao texto do modelo (false: quem grava cuida)
    property real baselineInset: theme.layout.baselineInset   // do texto até a linha da pauta
    property real fontSize: theme.layout.bodySize
    property real boxSize: theme.layout.boxSize
    property string itemId: ""       // vazio: o campo de tarefa nova
    // Tarefa que repete: antes de editar, a pergunta "só este dia / este e os
    // próximos" (ScopeAsk, em Main.qml). A resposta vale até sair da edição.
    property bool recurring: false
    property string repeatText: ""     // a regra em palavras ("toda segunda"), para a dica do ↻
    property string scope: ""        // "" = ainda não perguntou nesta edição
    readonly property real repeatSize: theme.layout.repeatSize
    // Evento do Google Agenda: só leitura (mão única). Ponto na cor da agenda no lugar
    // da caixa; sem ↻ nem esticar; clicar no texto ou no horário abre a ficha.
    property bool locked: false
    property string dotColor: ""
    property bool timeOff: false     // horário fora do lugar (fora da faixa do dia, na 1ª ou última linha): marca-texto vermelho

    // Um clique seleciona (agendaPage.selectedId: a ficha abre e o teclado age sobre a
    // tarefa); dois cliques, ou Enter, editam. (2026-12-15, pedido do usuário: um
    // clique só já abria a edição.) O campo de tarefa nova continua num clique só.
    property bool selected: false
    signal selectRequested()

    // Arrastar a tarefa (TaskDrag): fora da edição, apertar no texto ou no horário e puxar
    // move. null = não se arrasta (nem se seleciona).
    property var dragSource: null

    signal commit(string text, string scope)
    signal toggleDoneRequested()
    signal toggleImportantRequested(string scope)
    signal moveFocus(int delta)
    // esticar pela borda (edge: -1 = a de cima, o início; 1 = a de baixo, o fim): dy em
    // unidades lógicas desde o clique (a linha não se move)
    signal stretchStarted()
    signal stretchMoved(int edge, real dy)
    signal stretchEnded()
    // clicou no horário: abrir o ajuste de horário em cima dele
    signal timeClicked(var anchor, string scope)

    readonly property bool hasText: input.text.length > 0
    readonly property bool editing: input.activeFocus
    // texto que não cabe: fora da edição termina em "…"
    readonly property bool truncated: hasText && !input.activeFocus && input.contentWidth > input.width
    // links do texto: fora da edição aparecem sublinhados, e um clique abre o navegador
    readonly property var links: input.activeFocus ? [] : agenda.links(input.text)
    readonly property bool linked: links.length > 0
    readonly property real textW: linked ? linkedText.textW : truncated ? shownText.contentWidth
                                            : Math.min(input.contentWidth, input.width)

    function focusEditor(scope) {
        if (scope) ed.scope = scope
        input.forceActiveFocus()
        input.cursorPosition = input.text.length
    }
    // then(scope) roda já (tarefa avulsa, ou já perguntou) ou depois da resposta;
    // cancel() se a pergunta for descartada
    function needScope(anchor, then, cancel) {
        if (!ed.recurring) { then("day"); return }
        if (ed.scope !== "") { then(ed.scope); return }
        scopeAsk.ask(anchor || input, then, cancel)
    }
    onEditingChanged: if (!editing) Qt.callLater(function() { if (!ed.editing) ed.scope = "" })
    readonly property bool repeatRoom: ed.recurring && !ed.locked && ed.hasText
    function askErase() {
        ed.commitNow()
        eraseAsk.ask(input, ed.itemId, ed.title, ed.recurring)
    }
    // dois cliques no texto (cursor em `at`) ou Enter na tarefa selecionada (cursor no fim)
    function startEdit(at) {
        ed.needScope(input, function(s) {
            if (ed.recurring) ed.scope = s
            input.forceActiveFocus()
            input.cursorPosition = at === undefined ? input.text.length : at
        })
    }
    // atalhos da tarefa selecionada (DailyPage) e da que está em edição
    function act(what) {
        if (ed.locked) return
        if (what === "edit") { ed.startEdit(); return }
        if (what === "erase") { if (ed.itemId !== "") ed.askErase(); return }
        ed.commitNow()
        if (what === "done") ed.toggleDoneRequested()
        else if (what === "important") ed.needScope(input, function(s) { ed.toggleImportantRequested(s) })
    }
    function commitNow() {
        if (input.text !== ed.title) {
            ed.commit(input.text, ed.scope || "day")
            // "14:00 x" digitado aqui pode ir para outra linha: o campo volta
            // ao que o modelo diz (fica igual quando a tarefa é desta linha)
            if (ed.selfSync) Qt.callLater(ed.syncText)
        }
    }
    // O texto não usa binding: digitar ou Esc (text = …) quebraria o vínculo
    // com o modelo, e uma troca de data deixaria o texto antigo no campo.
    function syncText() { if (input.text !== ed.title) input.text = ed.title }
    onTitleChanged: syncText()
    Component.onCompleted: syncText()

    InkBox {
        id: box
        objectName: "doneBox"
        width: ed.boxSize; height: ed.boxSize
        anchors.bottom: parent.bottom
        anchors.bottomMargin: ed.baselineInset - 2
        visible: ed.hasText && !ed.locked
        checked: ed.done
        tone: boxTip.hovered ? "ink" : "inkMuted"
        seedKey: ed.seedKey + ".box"
        TapHandler { onTapped: { ed.commitNow(); ed.toggleDoneRequested() } }
        TipHover { id: boxTip; tip: ed.done ? "Desmarcar como concluída" : "Marcar como concluída" }
    }

    InkGlyph {
        id: dot
        glyph: "dot"
        visible: ed.locked && ed.hasText
        width: theme.google.dotSize; height: theme.google.dotSize
        x: (ed.boxSize - width) / 2
        anchors.bottom: parent.bottom
        anchors.bottomMargin: ed.baselineInset - 2 + (ed.boxSize - height) / 2
        customColor: ed.dotColor || theme.google.dotFallback
        seedKey: ed.seedKey + ".dot"
    }

    // Marca-texto sobre a tarefa importante (fica sob a tinta, como no papel).
    InkMarker {
        visible: ed.important && ed.hasText
        x: input.x - 3
        width: ed.textW + 6
        height: Math.round(ed.fontSize * 0.95)
        anchors.bottom: parent.bottom
        anchors.bottomMargin: ed.baselineInset - Math.round(ed.fontSize * 0.2)
        customColor: prefs.markerColor
        seedKey: ed.seedKey + ".marker"
    }

    // horário fora do lugar: marca-texto vermelho por baixo, para chamar a atenção
    InkMarker {
        visible: ed.timeOff && timeText.visible
        x: timeText.x - 2
        width: timeText.implicitWidth + 4
        height: Math.round(theme.layout.lineTimeSize * 0.95)
        anchors.bottom: parent.bottom
        anchors.bottomMargin: ed.baselineInset - Math.round(theme.layout.lineTimeSize * 0.2)
        customColor: theme.google.offMarker
        seedKey: ed.seedKey + ".off"
    }
    Text {
        textFormat: Text.PlainText
        id: timeText
        visible: ed.timeLabel !== "" && ed.hasText
        x: ed.boxSize + 6
        anchors.baseline: parent.bottom
        anchors.baselineOffset: -ed.baselineInset
        text: ed.timeLabel
        font.family: theme.fonts.body
        font.pixelSize: theme.layout.lineTimeSize
        color: timeArea.containsMouse ? theme.palette.ink : theme.palette.inkMuted
        MouseArea {
            id: timeArea
            objectName: "timeArea"
            anchors.fill: parent
            anchors.margins: -2
            hoverEnabled: true
            onContainsMouseChanged: containsMouse ? hoverTip.show(timeText, ed.locked ? "Ver detalhes" : "Mudar o horário")
                                                  : hoverTip.hide(timeText)
            preventStealing: true
            cursorShape: pull.cursor(timeArea, mouseX, mouseY, Qt.PointingHandCursor)
            onPressed: (mouse) => { if (ed.dragSource && !ed.locked) pull.press(timeArea, mouse) }
            onPositionChanged: (mouse) => { if (pressed && ed.dragSource && !ed.locked) pull.move(timeArea, mouse) }
            onCanceled: if (ed.dragSource && !ed.locked) pull.cancel()
            onReleased: (mouse) => {
                if (ed.locked) { if (containsMouse) ed.selectRequested(); return }
                if (ed.dragSource && pull.release()) return
                if (!containsMouse) return
                ed.commitNow(); ed.needScope(timeText, function(s) { ed.timeClicked(timeText, s) })
            }
        }
    }

    TextInput {
        id: input
        x: ed.boxSize + 7 + (timeText.visible ? timeText.implicitWidth + 5 : 0)
        width: parent.width - x
               - 4
               - (ed.repeatRoom ? ed.repeatSize + 2 : 0)
               - (extraText.visible ? extraText.implicitWidth + 4 : 0)
        anchors.baseline: parent.bottom
        anchors.baselineOffset: -ed.baselineInset
        font.family: theme.fonts.body
        font.pixelSize: ed.fontSize
        color: ed.done ? theme.palette.inkMuted : theme.palette.ink
        selectionColor: theme.palette.highlight
        selectedTextColor: theme.palette.ink
        selectByMouse: true
        clip: true
        opacity: ed.truncated || ed.linked ? 0 : 1      // o texto cortado aparece em shownText
        // fora da edição mostra o começo do texto (sem rolar até o cursor)
        autoScroll: activeFocus
        maximumLength: agenda.maxTitle
        // tarefa que repete: só escreve depois da pergunta (chegar pelo ↑/↓ não edita)
        readOnly: ed.locked || (ed.recurring && ed.scope === "")
        onEditingFinished: ed.commitNow()
        Keys.onUpPressed: ed.moveFocus(-1)
        Keys.onDownPressed: ed.moveFocus(1)
        Keys.onEscapePressed: { ed.syncText(); focus = false }
        Keys.onPressed: (event) => {
            if (ed.locked) return               // só leitura: nem Ctrl+I/Ctrl+D
            if (event.modifiers & Qt.ControlModifier) {
                if (event.key === Qt.Key_I) { ed.act("important"); event.accepted = true }
                else if (event.key === Qt.Key_D) { ed.act("done"); event.accepted = true }
                else if (event.key === Qt.Key_Delete && ed.itemId !== "") { ed.act("erase"); event.accepted = true }
                return
            }
            if (!input.readOnly) return
            var erase = event.key === Qt.Key_Backspace || event.key === Qt.Key_Delete
            var skip = [Qt.Key_Return, Qt.Key_Enter, Qt.Key_Tab, Qt.Key_Backtab, Qt.Key_Escape]
            if (!erase && (event.text === "" || skip.indexOf(event.key) >= 0)) return
            var typed = erase ? "" : event.text
            event.accepted = true
            ed.needScope(input, function(s) {
                ed.scope = s
                ed.focusEditor()
                if (typed) input.insert(input.cursorPosition, typed)
            })
        }
    }
    // Puxar a tarefa pelo texto ou pelo horário. Pelo meio, ela anda inteira (TaskDrag). Perto
    // da borda de cima ou de baixo (theme.layout.lineEdge), puxar para cima ou para baixo a
    // estica, e ela vira bloco (2026-12-16, pedido do usuário, no lugar da alça "="); puxar
    // para o lado, mesmo pela borda, move (é assim que se vai ao calendário).
    QtObject {
        id: pull
        property int edge: 0              // a borda onde se apertou: -1, 0, 1
        property bool stretching: false
        property point from
        function edgeAt(y) {
            if (!ed.stretchable || ed.locked || !ed.dragSource) return 0
            return y < theme.layout.lineEdge ? -1 : y >= ed.height - theme.layout.lineEdge ? 1 : 0
        }
        function cursor(area, x, y, rest) {
            if (stretching) return Qt.SizeVerCursor
            if (area.pressed && taskDrag.dragging) return taskDrag.cursor
            return area.containsMouse && edgeAt(area.y + y + (area.parent === ed ? 0 : area.parent.y))
                   ? Qt.SizeVerCursor : rest
        }
        function press(area, mouse) {
            stretching = false
            from = area.mapToItem(ed, mouse.x, mouse.y)
            edge = edgeAt(from.y)
            taskDrag.press(area, mouse, ed.dragSource)
        }
        function move(area, mouse) {
            var p = area.mapToItem(ed, mouse.x, mouse.y)
            var dx = Math.abs(p.x - from.x), dy = p.y - from.y
            if (!stretching && edge && !taskDrag.dragging) {
                if (Math.abs(dy) >= theme.layout.edgeStart && Math.abs(dy) > dx) {
                    taskDrag.cancel()          // deixa de ser um arrasto da tarefa inteira
                    stretching = true
                    ed.stretchStarted()
                } else if (dx < Qt.styleHints.startDragDistance) return
            }
            if (stretching) ed.stretchMoved(edge, dy)
            else taskDrag.move(area, mouse)
        }
        function cancel() { if (!release()) taskDrag.cancel() }
        // true = foi arrasto ou esticada; false = foi um clique
        function release() {
            if (!stretching) return taskDrag.release()
            stretching = false
            ed.stretchEnded()
            return true
        }
    }

    // Fora da edição, o texto (e o papel vazio depois dele) arrasta a tarefa; um clique
    // seleciona e dois põem o cursor ali (tarefa que repete: a pergunta vem antes).
    // Em edição, o mouse volta a ser do campo (selecionar texto).
    MouseArea {
        id: bodyArea
        objectName: "bodyArea"
        x: input.x; width: input.width; height: parent.height
        enabled: ed.dragSource !== null && !ed.locked && ed.hasText
                 && (!input.activeFocus || (ed.recurring && ed.scope === ""))
        visible: enabled
        hoverEnabled: true
        preventStealing: true
        property bool twice: false
        LinkSpot { id: bodyLink; area: bodyArea; label: linkedText }
        cursorShape: pull.cursor(bodyArea, mouseX, mouseY, bodyLink.hot ? Qt.PointingHandCursor : Qt.OpenHandCursor)
        onPressed: (mouse) => { twice = false; pull.press(bodyArea, mouse) }
        onDoubleClicked: twice = true          // age ao soltar: o 2º clique ainda pode arrastar
        onPositionChanged: (mouse) => { if (pressed) pull.move(bodyArea, mouse) }
        onCanceled: pull.cancel()
        onReleased: (mouse) => {
            if (pull.release()) return
            if (!twice && bodyLink.open(mouse)) return
            if (twice) ed.startEdit(input.positionAt(mouse.x))
            else ed.selectRequested()
        }
    }

    // Só leitura: clicar no texto abre a ficha, com quando, de qual agenda e onde.
    MouseArea {
        id: lockGuard
        objectName: "lockGuard"
        x: input.x; width: input.width; height: parent.height
        enabled: ed.locked && ed.hasText
        visible: enabled
        hoverEnabled: true
        LinkSpot { id: lockLink; area: lockGuard; label: linkedText }
        cursorShape: Qt.PointingHandCursor
        onClicked: (mouse) => { if (!lockLink.open(mouse)) ed.selectRequested() }
    }

    // Texto cortado: "…" no fim (o texto inteiro está na ficha, TaskCard).
    Text {
        textFormat: Text.PlainText
        id: shownText
        visible: ed.truncated && !ed.linked
        x: input.x
        anchors.baseline: input.baseline
        width: input.width
        text: input.text
        elide: Text.ElideRight
        font: input.font
        color: input.color
    }

    LinkedText {
        id: linkedText
        visible: ed.linked
        x: input.x
        anchors.baseline: input.baseline
        width: input.width
        text: input.text
        links: ed.links
        font: input.font
        color: input.color
    }

    InkStrike {
        visible: ed.done && ed.hasText
        x: input.x - 3
        width: ed.textW + 6
        height: Math.round(ed.fontSize * 0.6)
        anchors.bottom: parent.bottom
        anchors.bottomMargin: ed.baselineInset - 1
        seedKey: ed.seedKey + ".strike"
    }

    // "+N": além de 4 colunas, o que sobra fica no banco, sem lugar próprio
    Text {
        textFormat: Text.PlainText
        id: extraText
        visible: ed.extra > 0 && ed.hasText
        anchors.right: ed.repeatRoom ? repeatTool.left : parent.right
        anchors.rightMargin: 3
        anchors.baseline: parent.bottom
        anchors.baselineOffset: -ed.baselineInset
        text: "+" + ed.extra
        font.family: theme.fonts.body
        font.pixelSize: theme.layout.lineTimeSize
        color: theme.palette.accent
    }

    // ↻: só um sinal, na tarefa que repete (a regra se muda na ficha)
    InkGlyph {
        id: repeatTool
        objectName: "repeatTool"
        glyph: "repeat"
        width: ed.repeatRoom ? ed.repeatSize : 0
        height: ed.repeatSize
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.bottomMargin: Math.max(1, ed.baselineInset - 4)
        visible: ed.repeatRoom
        tone: "inkMuted"
        seedKey: ed.seedKey + ".repeat"
        TipHover {
            cursorShape: Qt.ArrowCursor
            tip: "Tarefa recorrente: se repete em intervalos definidos"
                 + (ed.repeatText ? " (" + ed.repeatText + ")" : "")
        }
    }
}
