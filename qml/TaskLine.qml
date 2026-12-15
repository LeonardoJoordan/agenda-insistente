import QtQuick
import PaperKit

// Uma linha da pauta (meia hora). Na primeira linha da hora, o rótulo da hora,
// centrado no bloco da hora, na altura da linha do meio.
// O que acontece no mesmo horário divide a linha em colunas iguais (até 4):
// as tarefas que começam aqui (entries), os blocos que a cruzam (desenhados pela
// DailyPage) e, se sobrar coluna, um campo vazio para escrever uma tarefa nova.
Item {
    id: line
    required property int index
    required property string hourLabel
    required property int lineInHour
    required property var entries    // [{itemId, title, important, done, timeLabel, extra, col, startMin, endMin}]
    required property int ncols
    required property int freeCol    // -1: sem coluna livre
    required property bool covered   // nada começa aqui e não sobra coluna: ↑/↓ pulam
    required property bool canAdd    // o "+" na frente da tarefa abre mais uma coluna
    // área das colunas, em coordenadas da linha (a mesma dos blocos)
    property real areaX: 0
    property real areaW: width
    readonly property real gap: theme.layout.blockGap
    readonly property real colW: (areaW - (ncols - 1) * gap) / ncols
    function colX(c) { return areaX + c * (areaW + gap) / ncols }

    readonly property real pxPerMin: height / agenda.minutesPerLine
    property bool stretchingNow: false
    z: stretchingNow ? 10 : 0

    signal moveFocus(int delta, int col)
    signal addRequested()            // "+": mais uma tarefa neste horário
    signal zoomRequested(string itemId)
    signal timeEditRequested(string itemId, var anchor, string scope)
    signal repeatRequested(string itemId)

    function focusBlank() { if (blank.visible) blank.focusEditor() }
    function entryFor(id) {
        for (var i = 0; i < entryRep.count; i++) {
            var e = entryRep.itemAt(i)
            if (e && e.itemId === id) return e
        }
        return null
    }
    // ↑/↓ chegam na mesma coluna quando dá; senão no campo vazio ou na 1ª tarefa
    function focusEditor(col) {
        for (var i = 0; i < entryRep.count; i++) {
            var e = entryRep.itemAt(i)
            if (e && e.entry.col === col) { e.focusEditor(); return }
        }
        if (blank.visible) { blank.focusEditor(); return }
        var first = entryRep.itemAt(0)
        if (first) first.focusEditor()
    }
    // Grava fora do tratador do sinal (gravar recria os delegados das tarefas)
    // e devolve o cursor à tarefa, se ela estava em edição e continua aqui.
    // Um dia de tarefa que repete muda de id ao ser gravado (agenda.resolveId acha o novo);
    // o cursor volta com a mesma resposta (scope), sem perguntar de novo.
    function apply(id, fn, refocus, scope) {
        Qt.callLater(function() {
            fn()
            line.stretchingNow = false
            var e = line.entryFor(agenda.resolveId(id))
            if (!e) return
            e.stretching = false
            e.dragEnd()
            e.sync()
            if (refocus) e.focusEditor(scope)
        })
    }

    Text {
        textFormat: Text.PlainText
        id: hourText
        visible: line.hourLabel !== ""
        text: line.hourLabel
        // centro dos algarismos no meio do bloco de agenda.linesPerHour linhas
        anchors.baseline: parent.top
        anchors.baselineOffset: line.height * agenda.linesPerHour / 2 + digits.tightBoundingRect.height / 2
        font.family: theme.fonts.body
        font.pixelSize: theme.layout.hourSize
        color: theme.palette.inkMuted
    }
    TextMetrics { id: digits; font: hourText.font; text: "00:00" }

    // "+" na frente da caixa (como o do bloco): abre mais uma coluna nesta linha
    InkGlyph {
        id: addGlyph
        glyph: "plus"
        visible: line.canAdd
        width: theme.layout.splitSize; height: theme.layout.splitSize
        x: line.areaX - width - theme.layout.splitGap
        y: line.height - (theme.layout.baselineInset - 2) - theme.layout.boxSize * 0.43 - height / 2
        tone: addArea.containsMouse ? "ink" : "inkMuted"
        seedKey: "slot." + agenda.selectedDate + "." + line.index + ".add"
        TipHover { tip: "Outra tarefa neste horário" }
        MouseArea {
            id: addArea
            objectName: "addArea"
            anchors.fill: parent
            anchors.margins: -3
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: line.addRequested()
        }
    }

    // campo vazio: tarefa nova no horário da linha (ou no horário digitado na frente)
    TaskEditor {
        id: blank
        objectName: "blankEditor"
        visible: line.freeCol >= 0
        x: line.colX(Math.max(0, line.freeCol)) + theme.layout.blockPad
        width: line.colW - theme.layout.blockPad
        height: line.height
        seedKey: "slot." + agenda.selectedDate + "." + line.index
        compactTools: line.ncols > 1
        onCommit: (t) => {
            var col = line.freeCol, editing = blank.editing
            agenda.setSlotTitle(line.index, t)
            // limpa já: ao perder o foco (o cursor vai para a tarefa nova),
            // o texto ainda no campo seria gravado de novo
            blank.syncText()
            // Enter: o cursor segue a tarefa recém-criada
            if (editing) Qt.callLater(function() { line.focusEditor(col) })
        }
        onMoveFocus: (d) => line.moveFocus(d, line.freeCol)
    }

    Repeater {
        id: entryRep
        model: line.entries
        delegate: LineEntry {
            required property var modelData
            entry: modelData
            lineIndex: line.index
            compact: line.ncols > 1
            pxPerMin: line.pxPerMin
            x: line.colX(modelData.col) + theme.layout.blockPad
            width: line.colW - theme.layout.blockPad
            height: line.height
            seedKey: "slot." + agenda.selectedDate + "." + line.index + "." + modelData.col
            onStretchingChanged: line.stretchingNow = stretching
            onCommitText: (id, t, editing, sc) => {
                var ag = agenda
                line.apply(id, function() { ag.setItemTitle(id, t, sc) }, editing, sc)
            }
            onDoneRequested: (id, v, editing) => {
                var ag = agenda
                line.apply(id, function() { ag.setDone(id, v) }, editing)
            }
            onImportantRequested: (id, v, editing, sc) => {
                var ag = agenda
                line.apply(id, function() { ag.setImportant(id, v, sc) }, editing, sc)
            }
            onTimesRequested: (id, s, e, sc) => {
                var ag = agenda
                line.apply(id, function() { ag.setItemTimes(id, s, e, sc) }, false)
            }
            onMoveFocus: (d) => line.moveFocus(d, modelData.col)
            onZoomRequested: (id) => line.zoomRequested(id)
            onTimeEditRequested: (id, anchor, sc) => line.timeEditRequested(id, anchor, sc)
            onRepeatRequested: (id) => line.repeatRequested(id)
        }
    }
}
