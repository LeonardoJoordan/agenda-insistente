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
    property bool stretchable: false // mostra a alça de esticar (vira bloco)
    // coluna estreita: a estrela só aparece na edição, na seleção ou se importante (não ao passar
    // o mouse) e só então toma espaço; assim o texto não encolhe sob o mouse e a
    // lupa não foge do cursor. A alça continua igual (espaço sempre reservado).
    property bool compactTools: false
    property bool selfSync: true     // depois de gravar, volta ao texto do modelo (false: quem grava cuida)
    property real baselineInset: theme.layout.baselineInset   // do texto até a linha da pauta
    property real fontSize: theme.layout.bodySize
    property real boxSize: theme.layout.boxSize
    property real starSize: theme.layout.starSize
    property string itemId: ""       // vazio: o campo de tarefa nova
    property bool repeatable: false  // mostra o ↻ (abre o post-it "Repetir")
    // Tarefa que repete: antes de editar, a pergunta "só este dia / este e os
    // próximos" (ScopeAsk, em Main.qml). A resposta vale até sair da edição.
    property bool recurring: false
    property string repeatText: ""     // a regra em palavras ("toda segunda"), para a dica do ↻
    property string scope: ""        // "" = ainda não perguntou nesta edição
    readonly property real repeatSize: theme.layout.repeatSize
    // Evento do Google Agenda: só leitura (mão única). Ponto na cor da agenda no lugar
    // da caixa; sem ✱, ↻ nem alça; clicar no texto ou no horário abre o post-it.
    property bool locked: false
    property string dotColor: ""
    property bool timeOff: false     // horário fora do lugar (fora da faixa do dia, na 1ª ou última linha): marca-texto vermelho

    // Um clique seleciona (agendaPage.selectedId: os ícones ficam à vista e o teclado age
    // sobre a tarefa); dois cliques, ou Enter, editam. (2026-12-15, pedido do usuário: um
    // clique só já abria a edição.) O campo de tarefa nova continua num clique só.
    property bool selected: false
    // na coluna estreita os ícones tomam espaço do texto: só entram depois do prazo do
    // duplo clique, senão o 2º clique cairia num deles
    readonly property bool toolsOn: input.activeFocus
                                    || (selected && (!compactTools || agendaPage.selectionSettled))
    signal selectRequested()

    // Arrastar a tarefa (TaskDrag): fora da edição, apertar no texto ou no horário e puxar
    // move. null = não se arrasta (nem se seleciona).
    property var dragSource: null

    signal commit(string text, string scope)
    signal toggleDoneRequested()
    signal toggleImportantRequested(string scope)
    signal repeatRequested()
    signal moveFocus(int delta)
    // alça de esticar: dy em unidades lógicas desde o clique (a linha não se move)
    signal stretchStarted()
    signal stretchMoved(real dy)
    signal stretchEnded()
    // lupa depois do "…": mostrar o texto inteiro num post-it
    signal zoomRequested()
    // clicou no horário: abrir o ajuste de horário em cima dele
    signal timeClicked(var anchor, string scope)

    readonly property bool hasText: input.text.length > 0
    readonly property bool editing: input.activeFocus
    // texto que não cabe: fora da edição termina em "…" seguido da lupa
    readonly property bool truncated: hasText && !input.activeFocus && input.contentWidth > input.width
    readonly property real textW: truncated ? shownText.contentWidth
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
    readonly property bool starRoom: !ed.locked && (!ed.compactTools || star.visible)
    readonly property bool repeatRoom: ed.repeatable && !ed.locked && (!ed.compactTools || repeatTool.visible)
    // borracha: só em tarefa gravada (o campo de tarefa nova não tem o que apagar)
    readonly property bool eraseRoom: ed.itemId !== "" && !ed.locked && (!ed.compactTools || eraser.visible)
    function askErase() {
        ed.commitNow()
        eraseAsk.ask(eraser.visible ? eraser : input, ed.itemId, ed.title, ed.recurring)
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

    HoverHandler { id: hover }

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
            cursorShape: pressed && taskDrag.dragging ? taskDrag.cursor : Qt.PointingHandCursor
            onPressed: (mouse) => { if (ed.dragSource && !ed.locked) taskDrag.press(timeArea, mouse, ed.dragSource) }
            onPositionChanged: (mouse) => { if (pressed && ed.dragSource && !ed.locked) taskDrag.move(timeArea, mouse) }
            onCanceled: if (ed.dragSource && !ed.locked) taskDrag.cancel()
            onReleased: (mouse) => {
                if (ed.locked) { if (containsMouse) ed.zoomRequested(); return }
                if (ed.dragSource && taskDrag.release()) return
                if (!containsMouse) return
                ed.commitNow(); ed.needScope(timeText, function(s) { ed.timeClicked(timeText, s) })
            }
        }
    }

    TextInput {
        id: input
        x: ed.boxSize + 7 + (timeText.visible ? timeText.implicitWidth + 5 : 0)
        width: parent.width - x
               - (ed.starRoom ? ed.starSize + 8 : 4)
               - (ed.repeatRoom ? ed.repeatSize + 2 : 0)
               - (ed.eraseRoom ? theme.erase.iconSize + theme.erase.iconGap : 0)
               - (extraText.visible ? extraText.implicitWidth + 4 : 0)
               - (ed.stretchable && !ed.locked ? theme.layout.gripSize + 3 : 0)
        anchors.baseline: parent.bottom
        anchors.baselineOffset: -ed.baselineInset
        font.family: theme.fonts.body
        font.pixelSize: ed.fontSize
        color: ed.done ? theme.palette.inkMuted : theme.palette.ink
        selectionColor: theme.palette.highlight
        selectedTextColor: theme.palette.ink
        selectByMouse: true
        clip: true
        opacity: ed.truncated ? 0 : 1      // o texto cortado aparece em shownText
        // fora da edição mostra o começo do texto (sem rolar até o cursor)
        autoScroll: activeFocus
        maximumLength: 120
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
    // Fora da edição, o texto (e o papel vazio até os ícones) arrasta a tarefa; um clique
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
        cursorShape: pressed && taskDrag.dragging ? taskDrag.cursor : Qt.OpenHandCursor
        onPressed: (mouse) => { twice = false; taskDrag.press(bodyArea, mouse, ed.dragSource) }
        onDoubleClicked: twice = true          // age ao soltar: o 2º clique ainda pode arrastar
        onPositionChanged: (mouse) => { if (pressed) taskDrag.move(bodyArea, mouse) }
        onCanceled: taskDrag.cancel()
        onReleased: (mouse) => {
            if (taskDrag.release()) return
            if (twice) ed.startEdit(input.positionAt(mouse.x))
            else ed.selectRequested()
        }
    }

    // Só leitura: clicar no texto abre o post-it com quando, de qual agenda e onde.
    MouseArea {
        id: lockGuard
        objectName: "lockGuard"
        x: input.x; width: input.width; height: parent.height
        enabled: ed.locked && ed.hasText
        visible: enabled
        cursorShape: Qt.PointingHandCursor
        onClicked: ed.zoomRequested()
    }

    // Texto cortado: "…" no fim e a lupa logo depois; clicar na lupa abre o post-it.
    Text {
        textFormat: Text.PlainText
        id: shownText
        visible: ed.truncated
        x: input.x
        anchors.baseline: input.baseline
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
        visible: ed.truncated
        width: theme.layout.loupeSize; height: theme.layout.loupeSize
        x: shownText.x + shownText.contentWidth + 2
        anchors.bottom: parent.bottom
        anchors.bottomMargin: ed.baselineInset - 2
        tone: loupeArea.containsMouse ? "ink" : "inkMuted"
        seedKey: ed.seedKey + ".loupe"
        TipHover { tip: "Ver o texto inteiro" }
        MouseArea {
            id: loupeArea
            anchors.fill: parent
            anchors.margins: -3
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: ed.zoomRequested()
        }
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
        anchors.right: ed.stretchable ? grip.left : ed.repeatRoom ? repeatTool.left : star.left
        anchors.rightMargin: 3
        anchors.baseline: parent.bottom
        anchors.baselineOffset: -ed.baselineInset
        text: "+" + ed.extra
        font.family: theme.fonts.body
        font.pixelSize: theme.layout.lineTimeSize
        color: theme.palette.accent
    }

    // Alça de esticar: puxar para baixo (fim) ou para cima (início) transforma a tarefa num bloco.
    InkGlyph {
        id: grip
        glyph: "grip"
        width: ed.stretchable && !ed.locked ? theme.layout.gripSize : 0
        height: theme.layout.gripSize * 0.7
        anchors.right: ed.repeatRoom ? repeatTool.left : ed.starRoom ? star.left : parent.right
        anchors.rightMargin: ed.stretchable && !ed.locked ? 3 : 0
        anchors.bottom: parent.bottom
        anchors.bottomMargin: ed.baselineInset - 2
        visible: ed.stretchable && !ed.locked && ed.hasText && (hover.hovered || ed.toolsOn || gripArea.pressed)
        tone: gripArea.pressed ? "accent" : gripTip.hovered ? "ink" : "inkMuted"
        seedKey: ed.seedKey + ".grip"
        TipHover { id: gripTip; cursorShape: Qt.SizeVerCursor
                   tip: gripArea.pressed ? "" : "Arraste para esticar: vira um bloco" }
        MouseArea {
            id: gripArea
            objectName: "gripArea"
            anchors.fill: parent
            anchors.margins: -4
            preventStealing: true
            cursorShape: Qt.SizeVerCursor
            property real pressY: 0
            onPressed: (mouse) => { pressY = mouse.y; ed.commitNow(); ed.stretchStarted() }
            onPositionChanged: (mouse) => ed.stretchMoved(mouse.y - pressY)
            onReleased: ed.stretchEnded()
            onCanceled: ed.stretchEnded()
        }
    }

    // ↻: sempre à vista na tarefa que repete (como a ✱ na importante); nas outras,
    // com o mouse em cima ou na edição. Abre o post-it "Repetir".
    InkGlyph {
        id: repeatTool
        objectName: "repeatTool"
        glyph: "repeat"
        width: ed.repeatRoom ? ed.repeatSize : 0
        height: ed.repeatSize
        anchors.right: ed.starRoom ? star.left : parent.right
        anchors.rightMargin: ed.repeatRoom ? 2 : 0
        anchors.bottom: parent.bottom
        anchors.bottomMargin: Math.max(1, ed.baselineInset - 4)
        visible: ed.repeatable && !ed.locked && ed.hasText
                 && (ed.recurring || (hover.hovered && !ed.compactTools) || ed.toolsOn)
        tone: ed.recurring || repeatArea.containsMouse ? "ink" : "inkMuted"
        seedKey: ed.seedKey + ".repeat"
        TipHover {
            tip: ed.recurring ? "Tarefa recorrente: se repete em intervalos definidos"
                                + (ed.repeatText ? " (" + ed.repeatText + ")" : "")
                              : "Repetir esta tarefa"
        }
        MouseArea {
            id: repeatArea
            objectName: "repeatArea"
            anchors.fill: parent
            anchors.margins: -3
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: { ed.commitNow(); ed.repeatRequested() }
        }
    }

    InkStar {
        id: star
        objectName: "star"
        width: ed.starSize; height: ed.starSize
        anchors.right: ed.eraseRoom ? eraser.left : parent.right
        anchors.rightMargin: ed.eraseRoom ? theme.erase.iconGap : 0
        anchors.bottom: parent.bottom
        anchors.bottomMargin: Math.max(1, ed.baselineInset - 4)
        visible: !ed.locked && ed.hasText && (ed.important || (hover.hovered && !ed.compactTools) || ed.toolsOn)
        active: ed.important
        hot: starTip.hovered
        seedKey: ed.seedKey + ".star"
        TapHandler {
            onTapped: { ed.commitNow(); ed.needScope(star, function(s) { ed.toggleImportantRequested(s) }) }
        }
        TipHover { id: starTip; tip: ed.important ? "Tirar o destaque" : "Destacar esta tarefa" }
    }

    // Borracha (2026-12-12, pedido do usuário): apagar a tarefa, com confirmação
    // (EraseAsk). No fim da linha, um vão depois da ✱; aparece junto com a ✱ e o ↻
    // (mouse em cima ou edição; na coluna estreita, só na edição). Também Ctrl+Delete.
    InkGlyph {
        id: eraser
        objectName: "eraser"
        glyph: "eraser"
        width: ed.eraseRoom ? theme.erase.iconSize : 0
        height: theme.erase.iconSize
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.bottomMargin: Math.max(1, ed.baselineInset - 4)
        visible: ed.itemId !== "" && !ed.locked && ed.hasText
                 && ((hover.hovered && !ed.compactTools) || ed.toolsOn)
        tone: eraseArea.containsMouse ? "accent" : "inkFaint"
        seedKey: ed.seedKey + ".eraser"
        TipHover { tip: "Apagar esta tarefa" }
        MouseArea {
            id: eraseArea
            objectName: "eraseArea"
            anchors.fill: parent
            anchors.margins: -3
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: ed.askErase()
        }
    }
}
