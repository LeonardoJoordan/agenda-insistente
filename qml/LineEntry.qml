import QtQuick
import PaperKit

// Uma tarefa de linha (até uma linha de duração) dentro da sua coluna. Mostra o editor e,
// enquanto a alça é puxada, o bloco que vai nascer. Quem grava é a TaskLine:
// gravar recria este delegado, então ele só avisa (com o id) e a linha cuida do resto.
Item {
    id: entryItem
    required property var entry          // {itemId, title, important, done, timeLabel, extra, col, startMin, endMin}
    property int lineIndex: 0
    property real pxPerMin: 1
    property string seedKey: ""
    property bool compact: false         // coluna estreita (linha dividida)
    readonly property string itemId: entry.itemId

    property bool stretching: false
    property int previewStart: entry.startMin
    property int previewEnd: entry.endMin

    // scope: tarefa que repete, "day" (só este dia) ou "following" (este e os próximos)
    signal commitText(string itemId, string text, bool editing, string scope)
    signal doneRequested(string itemId, bool value, bool editing)
    signal importantRequested(string itemId, bool value, bool editing, string scope)
    signal timesRequested(string itemId, int start, int end, string scope)
    signal moveFocus(int delta)
    signal zoomRequested(string itemId)
    signal timeEditRequested(string itemId, var anchor, string scope)
    signal repeatRequested(string itemId)

    function focusEditor(scope) { editor.focusEditor(scope) }
    function sync() { editor.syncText() }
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

    TaskEditor {
        id: editor
        anchors.fill: parent
        title: entryItem.entry.title
        done: entryItem.entry.done
        important: entryItem.entry.important
        timeLabel: entryItem.entry.timeLabel
        extra: entryItem.entry.extra
        stretchable: !entryItem.entry.off     // fora da faixa: o horário se ajusta no clique
        compactTools: entryItem.compact
        selfSync: false                  // a TaskLine ressincroniza depois de gravar
        seedKey: entryItem.seedKey
        itemId: entryItem.itemId
        recurring: !!entryItem.entry.recurring
        repeatText: entryItem.entry.repeatText || ""
        repeatable: true
        locked: !!entryItem.entry.readonly
        dotColor: entryItem.entry.color || ""
        timeOff: !!entryItem.entry.off
        onCommit: (t, sc) => entryItem.commitText(entryItem.itemId, t, editor.editing, sc)
        onToggleDoneRequested: entryItem.doneRequested(entryItem.itemId, !entryItem.entry.done, editor.editing)
        onToggleImportantRequested: (sc) => entryItem.importantRequested(entryItem.itemId,
                                                                         !entryItem.entry.important,
                                                                         editor.editing, sc)
        onMoveFocus: (d) => entryItem.moveFocus(d)
        onZoomRequested: entryItem.zoomRequested(entryItem.itemId)
        onTimeClicked: (anchor, sc) => entryItem.timeEditRequested(entryItem.itemId, anchor, sc)
        onRepeatRequested: entryItem.repeatRequested(entryItem.itemId)
        // A alça estica para os dois lados: para baixo estende o fim, para cima o início.
        onStretchStarted: {
            entryItem.previewStart = entryItem.entry.startMin
            entryItem.previewEnd = entryItem.entry.endMin
            entryItem.stretching = true
        }
        onStretchMoved: (dy) => {
            var step = agenda.snapMinutes
            var m = dy / entryItem.pxPerMin
            var s0 = entryItem.entry.startMin, e0 = entryItem.entry.endMin
            if (m >= 0) {
                entryItem.previewStart = s0
                entryItem.previewEnd = Math.max(e0, Math.min(agenda.viewEnd, Math.round((e0 + m) / step) * step))
            } else {
                entryItem.previewEnd = e0
                entryItem.previewStart = Math.min(s0, Math.max(agenda.viewStart, Math.round((s0 + m) / step) * step))
            }
        }
        onStretchEnded: {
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
}
