import QtQuick
import PaperKit

// Arrastar uma tarefa (de linha ou bloco): na folha muda o horário; sobre um dia do
// calendário, muda a data (o horário fica). Um só para a janela, por cima das folhas:
// a pauta recorta o que sai dela, então quem viaja é uma tirinha de papel.
//
// Quem é arrastável (LineEntry, BlockCard) chama, da sua MouseArea:
//   press(area, mouse, fonte) · move(area, mouse) · release() → true se foi arrasto
//   (false = clique) · cancel()
// e oferece:
//   dragInfo()             {itemId, title, timeLabel, line, recurring}
//   dragUpdate(dy, over)   dy na pauta desde o clique; over = o mouse está na folha
//   dragRect(td)           só as de linha: onde a tirinha pousa na folha
//   dragLabel()            horário da prévia
//   dragChanged()          o horário mudou?
//   dragCommit()           gravar o horário novo (chama clear() no fim)
//   dragEnd()              desistiu: volta ao normal
Item {
    id: td
    required property var page             // DailyPage
    required property var calendar         // CalendarNote

    // "" · "press" (clique, ainda sem arrastar) · "drag" · "ask" (soltou; pergunta do
    // escopo aberta) · "aborted" (Esc: espera o botão ser solto)
    property string phase: ""
    readonly property bool dragging: phase === "drag"
    property var source: null
    property var leaving: null             // a que acabou de ir para outro dia, até a tela atualizar
    property var info: ({})
    property real px: 0
    property real py: 0
    property real pressX: 0
    property real pressY: 0
    property real pressPauta: 0
    property bool overPage: false
    property var day: null                 // dia do calendário sob o mouse: {iso, past, same}
    property int arrow: 0                  // seta do mês sob o mouse: -1, 0, 1
    readonly property string targetIso: dragging && day && !day.past && !day.same ? day.iso : ""
    readonly property int cursor: !dragging ? Qt.OpenHandCursor
                                  : overPage || targetIso || arrow ? Qt.ClosedHandCursor : Qt.ForbiddenCursor
    readonly property alias card: card

    function press(area, mouse, src) {
        if (phase === "ask") return
        var p = area.mapToItem(td, mouse.x, mouse.y)
        pressX = p.x; pressY = p.y
        pressPauta = page.pautaYOf(td, p.x, p.y)
        source = src
        phase = "press"
    }
    function move(area, mouse) {
        if (phase !== "press" && phase !== "drag") return
        var p = area.mapToItem(td, mouse.x, mouse.y)
        px = p.x; py = p.y
        if (phase === "press") {
            if (Math.max(Math.abs(px - pressX), Math.abs(py - pressY)) < Qt.styleHints.startDragDistance) return
            info = source.dragInfo()
            hoverTip.hide(null)
            phase = "drag"
        }
        update()
    }
    function update() {
        if (phase !== "drag") return
        overPage = px < page.x + page.width
        day = overPage ? null : calendar.dayAt(td, px, py)
        arrow = overPage ? 0 : calendar.arrowAt(td, px, py)
        source.dragUpdate(overPage ? page.pautaYOf(td, px, py) - pressPauta : 0, overPage)
        place()
    }
    function release() {
        if (phase === "press") { clear(); return false }
        if (phase === "drag") drop()
        else if (phase === "aborted") clear()
        return true
    }
    function drop() {
        td.forceActiveFocus()              // um campo em edição grava antes
        if (targetIso) {
            var ag = agenda, id = info.itemId, iso = targetIso
            calendar.flash(iso)
            leaving = source
            clear()
            // gravar recria os delegados: nunca dentro do tratador do mouse
            Qt.callLater(function() {
                ag.moveToDay(id, iso)
                var src = td.leaving           // null: o delegado já foi embora (o normal)
                td.leaving = null
                if (src) src.dragEnd()
            })
        } else if (overPage && source.dragChanged()) {
            phase = "ask"
            source.dragCommit()
        } else cancel()
    }
    function clear() { source = null; phase = ""; day = null; arrow = 0; overPage = false }
    function cancel() {
        var src = source
        clear()
        if (src) src.dragEnd()
    }
    function abort() { cancel(); phase = "aborted" }
    // o delegado arrastado foi recriado no meio do gesto (sincronização): desiste
    function sourceGone(src) {
        if (source === src) clear()
        if (leaving === src) leaving = null
    }

    Shortcut { sequence: "Esc"; enabled: td.dragging; onActivated: td.abort() }

    // parado numa seta do calendário: vira o mês, para alcançar outros meses
    Timer {
        interval: theme.drag.arrowDwellMs
        repeat: true
        running: td.dragging && td.arrow !== 0
        onTriggered: { agenda.shiftMonth(td.arrow); td.update() }
    }
    // perto do alto ou do pé da pauta, quando ela não cabe na folha: rola
    Timer {
        readonly property real top: td.page.y + td.page.firstLineY + theme.drag.scrollEdge
        readonly property real bottom: td.page.y + td.page.linesBottom - theme.drag.scrollEdge
        readonly property int dir: td.py < top ? -1 : td.py > bottom ? 1 : 0
        interval: theme.drag.scrollMs
        repeat: true
        running: td.dragging && td.overPage && dir !== 0 && td.page.maxScroll > 0
        onTriggered: { td.page.scrollTo(td.page.scrollY + dir * td.page.pitch); td.update() }
    }

    // ---- a tirinha
    readonly property bool onLine: overPage && !!info.line
    function place() {
        if (onLine) {
            var r = source.dragRect(td)
            card.x = r.x; card.y = r.y
            card.width = r.w; card.height = r.h
            timeText.text = source.dragLabel()
            return
        }
        timeText.text = info.timeLabel || ""
        card.width = Math.min(theme.drag.slipMaxW,
                              Math.max(head.implicitWidth, hint.implicitWidth) + 2 * theme.drag.padX)
        card.height = theme.drag.slipH
        // abaixo e à direita do mouse, sem cobrir o dia apontado; sem espaço, à esquerda
        var m = card.shadowMargin
        var x = px + theme.drag.offsetX
        if (x + card.width + m > width) x = px - theme.drag.offsetX - card.width
        card.x = Math.max(m, x)
        card.y = Math.max(m, Math.min(height - card.height - m, py + theme.drag.offsetY))
    }
    function dayText(iso) {
        var d = new Date(iso + "T12:00:00")
        function two(n) { return (n < 10 ? "0" : "") + n }
        return ["dom", "seg", "ter", "qua", "qui", "sex", "sáb"][d.getDay()] + ", "
               + two(d.getDate()) + "/" + two(d.getMonth() + 1)
    }

    PaperCard {
        id: card
        objectName: "dragSlip"
        visible: (td.dragging && (td.onLine || !td.overPage)) || (td.phase === "ask" && td.onLine)
        seedKey: "drag.slip"
        shadow: theme.tip.shadow

        Item {
            id: head
            readonly property real inner: card.width - 2 * theme.drag.padX
            implicitWidth: timeText.implicitWidth + 6 + titleText.implicitWidth
            x: theme.drag.padX
            width: inner
            height: td.onLine ? card.height : theme.drag.slipH / 2
            Text {
                textFormat: Text.PlainText
                id: timeText
                objectName: "dragTime"
                anchors.baseline: titleText.baseline
                font.family: theme.fonts.body
                font.pixelSize: theme.layout.lineTimeSize
                color: td.onLine ? theme.palette.accent : theme.palette.inkMuted
                onTextChanged: if (td.dragging && !td.onLine) td.place()
            }
            Text {
                textFormat: Text.PlainText
                id: titleText
                x: timeText.implicitWidth + 6
                width: Math.min(implicitWidth, head.inner - x)
                anchors.verticalCenter: parent.verticalCenter
                anchors.verticalCenterOffset: td.onLine ? 0 : 2
                elide: Text.ElideRight
                text: td.info.title || ""
                font.family: theme.fonts.body
                font.pixelSize: td.onLine ? theme.layout.bodySize : theme.drag.titleSize
                color: theme.palette.ink
            }
        }
        Text {
            textFormat: Text.PlainText
            id: hint
            objectName: "dragHint"
            visible: !td.onLine
            x: theme.drag.padX
            y: theme.drag.slipH / 2
            text: td.day ? (td.day.past ? "esse dia já passou"
                            : td.day.same ? "já está neste dia"
                            : "para " + td.dayText(td.day.iso) + (td.info.recurring ? " (só esta vez)" : ""))
                  : td.arrow ? (td.arrow > 0 ? "próximo mês…" : "mês anterior…")
                  : "solte num dia do calendário"
            onTextChanged: if (td.dragging && !td.onLine) td.place()
            font.family: theme.fonts.body
            font.pixelSize: theme.drag.hintSize
            color: td.targetIso ? theme.palette.accent : theme.palette.inkMuted
        }
    }

    // Durante o gesto (mover ou esticar), o cursor é o do gesto, e não o do que está embaixo
    // do mouse. Não recebe cliques: quem apertou continua dono do mouse.
    MouseArea {
        anchors.fill: parent
        visible: td.dragging || !!td.page.resizing
        acceptedButtons: Qt.NoButton
        cursorShape: td.page.resizing ? Qt.SizeVerCursor : td.cursor
    }
}
