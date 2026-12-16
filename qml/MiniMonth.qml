import QtQuick
import PaperKit

// Escolher uma data dentro de um post-it: atalhos (hoje, amanhã, +1 semana) e o mês, com
// os dias que já passaram apagados (recusados). Usado para reagendar uma pendente
// (PendingNote) e para mudar a data na ficha da tarefa (TaskCard).
// show(iso) abre no mês de iso; picked(iso) avisa a escolha, e quem usa decide o que fazer.
Item {
    id: mm
    property string pickIso: ""
    property int viewY: 2026
    property int viewM: 0                 // 0–11, como no Date do JS
    property string seedKey: "month"
    readonly property real cellW: width / 7
    readonly property real cellH: 21
    readonly property real gridY: 78
    signal picked(string iso)

    implicitHeight: gridY + 6 * cellH

    function two(n) { return (n < 10 ? "0" : "") + n }
    function isoOf(d) { return d.getFullYear() + "-" + two(d.getMonth() + 1) + "-" + two(d.getDate()) }
    function dateOf(iso) { var p = iso.split("-"); return new Date(+p[0], +p[1] - 1, +p[2]) }
    function plusDays(iso, n) { var d = dateOf(iso); d.setDate(d.getDate() + n); return isoOf(d) }
    readonly property var months: ["JANEIRO", "FEVEREIRO", "MARÇO", "ABRIL", "MAIO", "JUNHO", "JULHO",
                                   "AGOSTO", "SETEMBRO", "OUTUBRO", "NOVEMBRO", "DEZEMBRO"]

    function show(iso) {
        pickIso = iso
        var d = dateOf(iso)
        viewY = d.getFullYear(); viewM = d.getMonth()
    }
    function pick(iso) { show(iso); picked(iso) }
    function shiftMonth(n) {
        var d = new Date(viewY, viewM + n, 1)
        viewY = d.getFullYear(); viewM = d.getMonth()
    }
    // semana começa no domingo, como o calendário
    readonly property var cells: {
        var first = new Date(viewY, viewM, 1)
        var offset = first.getDay()
        var days = new Date(viewY, viewM + 1, 0).getDate()
        var rows = Math.ceil((offset + days) / 7)
        var out = []
        for (var i = 0; i < rows * 7; i++) {
            var dn = i - offset + 1
            out.push(dn >= 1 && dn <= days ? isoOf(new Date(viewY, viewM, dn)) : "")
        }
        return out
    }

    Row {
        anchors.horizontalCenter: parent.horizontalCenter
        spacing: 18
        Repeater {
            model: [{ label: "hoje", days: 0 }, { label: "amanhã", days: 1 }, { label: "+1 semana", days: 7 }]
            delegate: MarkerAction {
                id: quick
                required property var modelData
                readonly property string iso: mm.plusDays(agenda.todayIso, modelData.days)
                objectName: "quick." + modelData.label
                text: modelData.label
                font.pixelSize: 17
                seedKey: mm.seedKey + ".quick." + modelData.days
                marked: mm.pickIso === quick.iso || hovered
                onClicked: mm.pick(quick.iso)
            }
        }
    }

    // mês: ‹ DEZEMBRO 2026 ›
    InkArrow {
        direction: -1
        width: 22; height: 26
        x: -4; y: 32
        seedKey: mm.seedKey + ".prevMonth"
        TapHandler { onTapped: mm.shiftMonth(-1) }
        HoverHandler { cursorShape: Qt.PointingHandCursor }
    }
    Text {
        textFormat: Text.PlainText
        anchors.horizontalCenter: parent.horizontalCenter
        y: 34
        text: mm.months[mm.viewM] + " " + mm.viewY
        font.family: theme.fonts.display
        font.pixelSize: 17
        font.bold: true
        color: theme.palette.ink
    }
    InkArrow {
        objectName: "nextMonth"
        direction: 1
        width: 22; height: 26
        x: mm.width - 18; y: 32
        seedKey: mm.seedKey + ".nextMonth"
        TapHandler { onTapped: mm.shiftMonth(1) }
        HoverHandler { cursorShape: Qt.PointingHandCursor }
    }
    Repeater {
        model: ["D", "S", "T", "Q", "Q", "S", "S"]
        delegate: Text {
            textFormat: Text.PlainText
            required property string modelData
            required property int index
            x: index * mm.cellW
            y: 58
            width: mm.cellW
            horizontalAlignment: Text.AlignHCenter
            text: modelData
            font.family: theme.fonts.display
            font.pixelSize: 13
            font.bold: true
            color: theme.palette.inkMuted
        }
    }
    Repeater {
        model: mm.cells
        delegate: Item {
            id: dayCell
            required property string modelData
            required property int index
            readonly property bool past: modelData !== "" && modelData < agenda.todayIso
            objectName: "day." + modelData
            x: (index % 7) * mm.cellW
            y: mm.gridY + Math.floor(index / 7) * mm.cellH
            width: mm.cellW
            height: mm.cellH
            visible: modelData !== ""
            Highlight {
                visible: dayCell.modelData === mm.pickIso
                anchors.fill: parent
                anchors.margins: 2
                seedKey: mm.seedKey + ".pick." + dayCell.modelData
            }
            HandCircle {
                visible: dayCell.modelData === agenda.todayIso
                anchors.centerIn: parent
                width: mm.cellH * 1.25; height: mm.cellH * 1.1
                seedKey: mm.seedKey + ".today." + dayCell.modelData
            }
            Text {
                textFormat: Text.PlainText
                anchors.centerIn: parent
                text: dayCell.modelData ? +dayCell.modelData.slice(8) : ""
                font.family: theme.fonts.body
                font.pixelSize: 15
                color: dayCell.past ? theme.palette.inkFaint : theme.palette.ink
            }
            TapHandler { enabled: !dayCell.past; onTapped: mm.pick(dayCell.modelData) }
            HoverHandler { cursorShape: dayCell.past ? Qt.ArrowCursor : Qt.PointingHandCursor }
        }
    }
}
