import QtQuick
import PaperKit

// Uma tarefa de linha (até uma linha de duração) dentro da sua coluna. Mostra o editor e,
// enquanto uma borda é puxada, o bloco que vai nascer. Quem grava é a TaskLine:
// gravar recria este delegado, então ele só avisa (com o id) e a linha cuida do resto.
Item {
    id: entryItem
    required property var entry          // {itemId, title, important, done, timeLabel, extra, col, startMin, endMin}
    property int lineIndex: 0
    property real pxPerMin: 1
    property string seedKey: ""
    readonly property string itemId: entry.itemId

    property bool stretching: false
    property int previewStart: entry.startMin
    property int previewEnd: entry.endMin

    // ---- arrastar (TaskDrag): na folha, anda de linha em linha e guarda os minutos
    // (07:15 uma linha abaixo = 07:45); o ajuste fino é clicar no horário. A tarefa fica
    // clarinha no lugar dela e a tirinha de papel mostra onde vai ficar.
    property bool moving: false
    property int moveLines: 0
    function dragInfo() {
        return { itemId: itemId, title: entry.title, timeLabel: entry.timeLabel, line: true,
                 recurring: !!entry.recurring }
    }
    function dragUpdate(dy, over) {
        moving = true
        if (!over || entry.off) { moveLines = 0; return }   // fora da faixa do dia: só muda de data
        var mpl = agenda.minutesPerLine
        var lo = Math.ceil((agenda.viewStart - entry.startMin) / mpl)
        var hi = Math.floor((agenda.viewEnd - entry.endMin) / mpl)
        moveLines = Math.max(Math.min(lo, 0), Math.min(Math.max(hi, 0), Math.round(dy / height)))
    }
    function dragRect(td) {
        var p = entryItem.mapToItem(td, 0, 0)
        return { x: p.x - theme.layout.blockPad, y: p.y + moveLines * height + 1,
                 w: width + theme.layout.blockPad, h: height }
    }
    function dragLabel() {
        return entry.off ? entry.timeLabel : clock(entry.startMin + moveLines * agenda.minutesPerLine)
    }
    function dragChanged() { return moveLines !== 0 }
    function dragCommit() {
        var d = moveLines * agenda.minutesPerLine
        var id = itemId, s = entry.startMin + d, e = entry.endMin + d
        editor.needScope(taskDrag.card, function(sc) { taskDrag.clear(); entryItem.timesRequested(id, s, e, sc) },
                         function() { taskDrag.cancel() })
    }
    function dragEnd() { moving = false; moveLines = 0 }
    Component.onDestruction: {
        if (taskDrag) taskDrag.sourceGone(entryItem)
        if (agendaPage && agendaPage.resizing === entryItem) agendaPage.resizing = null
    }

    // scope: tarefa que repete, "day" (só este dia) ou "following" (este e os próximos)
    signal commitText(string itemId, string text, bool editing, string scope)
    signal doneRequested(string itemId, bool value, bool editing)
    signal importantRequested(string itemId, bool value, bool editing, string scope)
    signal timesRequested(string itemId, int start, int end, string scope)
    signal moveFocus(int delta)
    signal timeEditRequested(string itemId, var anchor, string scope)

    function focusEditor(scope) { editor.focusEditor(scope) }
    function sync() { editor.syncText() }
    readonly property bool selected: itemId !== "" && agendaPage.selectedId === itemId
    function act(what) { editor.act(what) }          // atalhos da tarefa selecionada
    function clock(m) {
        var t = m % 1440
        var h = Math.floor(t / 60), mm = t % 60
        return (h < 10 ? "0" : "") + h + ":" + (mm < 10 ? "0" : "") + mm
    }

    InkBlock {
        visible: entryItem.stretching
        x: -theme.layout.blockPad
        y: (entryItem.previewStart - agenda.viewStart - entryItem.lineIndex * agenda.minutesPerLine)
           * entryItem.pxPerMin
        width: entryItem.width + theme.layout.blockPad
        height: (entryItem.previewEnd - entryItem.previewStart) * entryItem.pxPerMin
        markerColor: entryItem.entry.important ? prefs.markerColor : ""
        seedKey: entryItem.seedKey + ".ghost"
        Text {
            textFormat: Text.PlainText
            anchors.right: parent.right
            anchors.rightMargin: theme.layout.blockPad + 2
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 2
            text: entryItem.clock(entryItem.previewStart) + "–" + entryItem.clock(entryItem.previewEnd)
            font.family: theme.fonts.body
            font.pixelSize: theme.layout.blockTimeSize
            color: theme.palette.accent
        }
    }

    InkCorners {
        visible: entryItem.selected && !entryItem.moving && !entryItem.stretching
        x: -theme.layout.blockPad
        width: entryItem.width + theme.layout.blockPad + theme.select.lineOut
        height: entryItem.height
        seedKey: entryItem.seedKey + ".select"
    }

    TaskEditor {
        id: editor
        selected: entryItem.selected
        onSelectRequested: agendaPage.selectTask(entryItem.itemId)
        anchors.fill: parent
        dragSource: entryItem
        opacity: entryItem.moving ? theme.drag.dimOpacity : 1
        title: entryItem.entry.title
        done: entryItem.entry.done
        important: entryItem.entry.important
        timeLabel: entryItem.entry.timeLabel
        extra: entryItem.entry.extra
        stretchable: !entryItem.entry.off     // fora da faixa: o horário se ajusta no clique
        selfSync: false                  // a TaskLine ressincroniza depois de gravar
        seedKey: entryItem.seedKey
        itemId: entryItem.itemId
        recurring: !!entryItem.entry.recurring
        repeatText: entryItem.entry.repeatText || ""
        locked: !!entryItem.entry.readonly
        dotColor: entryItem.entry.color || ""
        timeOff: !!entryItem.entry.off
        onCommit: (t, sc) => entryItem.commitText(entryItem.itemId, t, editor.editing, sc)
        onToggleDoneRequested: entryItem.doneRequested(entryItem.itemId, !entryItem.entry.done, editor.editing)
        onToggleImportantRequested: (sc) => entryItem.importantRequested(entryItem.itemId,
                                                                         !entryItem.entry.important,
                                                                         editor.editing, sc)
        onMoveFocus: (d) => entryItem.moveFocus(d)
        onTimeClicked: (anchor, sc) => entryItem.timeEditRequested(entryItem.itemId, anchor, sc)
        // Puxada pela borda, a tarefa só cresce: a de baixo leva o fim, a de cima o início.
        onStretchStarted: {
            entryItem.previewStart = entryItem.entry.startMin
            entryItem.previewEnd = entryItem.entry.endMin
            entryItem.stretching = true
            agendaPage.resizing = entryItem
        }
        onStretchMoved: (edge, dy) => {
            var step = agenda.snapMinutes
            var m = dy / entryItem.pxPerMin
            var s0 = entryItem.entry.startMin, e0 = entryItem.entry.endMin
            if (edge > 0)
                entryItem.previewEnd = Math.max(e0, Math.min(agenda.viewEnd, Math.round((e0 + m) / step) * step))
            else
                entryItem.previewStart = Math.min(s0, Math.max(agenda.viewStart, Math.round((s0 + m) / step) * step))
        }
        onStretchEnded: {
            if (agendaPage.resizing === entryItem) agendaPage.resizing = null
            if (!entryItem.stretching) return
            if (entryItem.previewStart === entryItem.entry.startMin && entryItem.previewEnd === entryItem.entry.endMin) {
                entryItem.stretching = false
                return
            }
            // tarefa que repete: pergunta antes de gravar; descartar desfaz o esticar
            var id = entryItem.itemId, s0 = entryItem.previewStart, e0 = entryItem.previewEnd
            editor.needScope(editor, function(sc) { entryItem.timesRequested(id, s0, e0, sc) },
                             function() { entryItem.stretching = false })
        }
    }

    // botão direito: as ações da ficha, ao lado do mouse. Um TapHandler, e não uma MouseArea
    // por cima: ela imporia a seta comum e esconderia os cursores de mover (mão) e esticar (↕)
    TapHandler {
        acceptedButtons: Qt.RightButton
        gesturePolicy: TapHandler.ReleaseWithinBounds
        onTapped: (point) => agendaPage.menuFor(entryItem.itemId, entryItem, point.position.x, point.position.y)
    }
}
