import QtQuick
import PaperKit

// Bilhete do calendário mensal, preso por fita.
Item {
    id: note
    property real veil: 0          // 0–1: véu branco por cima (post-it da lupa aberto)
    readonly property var maskMargins: ({ l: 16, t: 26, r: 22, b: 24 })
    readonly property real gridX: 24
    readonly property real gridY: 99
    readonly property real gridW: note.width - 48
    readonly property real gridH: note.height - gridY - 20
    readonly property real cellW: gridW / 7
    readonly property real cellH: gridH / agenda.calendarRows

    PaperSheet {
        x: -28; y: -28
        width: note.width + 56; height: note.height + 56
        bleed: 28
        seedKey: "note.calendar"
    }
    SheetGrip { anchors.fill: parent }

    Tape {
        width: 150; height: 46
        anchors.horizontalCenter: parent.horizontalCenter
        y: -24
        angle: -2.5
        seedKey: "tape.calendar"
        z: 2
        veil: note.veil * theme.zoom.veilOpacity
    }

    InkArrow {
        direction: -1
        x: 26; y: theme.layout.calendarArrowY; width: 24; height: 28
        seedKey: "cal.prev"
        TapHandler { onTapped: agenda.shiftMonth(-1) }
        HoverHandler { cursorShape: Qt.PointingHandCursor }
    }
    Text {
        textFormat: Text.PlainText
        text: agenda.monthLabel
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.baseline: parent.top
        anchors.baselineOffset: theme.layout.calendarMonthBaseline
        font.family: theme.fonts.title        // Fredericka the Great: só tem o peso regular
        font.pixelSize: theme.layout.calendarMonthSize
        color: theme.palette.title
    }
    Text {
        textFormat: Text.PlainText
        text: agenda.calendarYear
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.baseline: parent.top
        anchors.baselineOffset: theme.layout.calendarYearBaseline
        font.family: theme.fonts.display
        font.bold: true
        font.pixelSize: theme.layout.calendarYearSize
        font.letterSpacing: theme.layout.calendarYearSpacing
        color: theme.palette.inkMuted
    }
    InkArrow {
        direction: 1
        x: note.width - 50; y: theme.layout.calendarArrowY; width: 24; height: 28
        seedKey: "cal.next"
        TapHandler { onTapped: agenda.shiftMonth(1) }
        HoverHandler { cursorShape: Qt.PointingHandCursor }
    }

    Repeater {
        model: ["D", "S", "T", "Q", "Q", "S", "S"]
        delegate: Text {
            textFormat: Text.PlainText
            required property string modelData
            required property int index
            x: note.gridX + index * note.cellW
            y: 68
            width: note.cellW
            horizontalAlignment: Text.AlignHCenter
            text: modelData
            font.family: theme.fonts.display
            font.pixelSize: theme.layout.calendarWeekdaySize
            font.bold: true
            color: theme.palette.ink
        }
    }

    RoughGrid {
        x: note.gridX - 4; y: note.gridY - 4
        width: note.gridW + 8; height: note.gridH + 8
        rows: agenda.calendarRows; cols: 7
        seedKey: "cal.grid." + agenda.calendarRows
    }

    Repeater {
        model: agenda.calendarCells
        delegate: Item {
            id: cell
            required property var modelData
            required property int index
            x: note.gridX + (index % 7) * note.cellW
            y: note.gridY + Math.floor(index / 7) * note.cellH
            width: note.cellW
            height: note.cellH
            visible: modelData.day > 0

            // fim de semana: rabisco às pressas dentro da célula (não é "folga":
            // só marca onde a semana começa e termina). Feriado (agenda de feriados do
            // Google, só os "Feriado", não as datas comemorativas): o mesmo rabisco.
            Scribble {
                visible: cell.index % 7 === 0 || cell.index % 7 === 6 || cell.modelData.holiday
                anchors.fill: parent
                seedKey: "cal.weekend." + cell.modelData.iso
            }
            Highlight {
                visible: cell.modelData.selected && !cell.modelData.today
                anchors.fill: parent
                anchors.margins: 5
                seedKey: "hl." + cell.modelData.iso
            }
            HandCircle {
                visible: cell.modelData.today
                anchors.centerIn: parent
                width: Math.min(note.cellW, note.cellH) * 1.0
                height: Math.min(note.cellW, note.cellH) * 0.95
                seedKey: "today." + cell.modelData.iso
            }
            Text {
                textFormat: Text.PlainText
                anchors.centerIn: parent
                text: cell.modelData.day
                font.family: theme.fonts.body
                font.pixelSize: theme.layout.calendarDaySize
                color: theme.palette.ink
            }
            Rectangle {
                visible: cell.modelData.hasItems
                width: 4; height: 4; radius: 2
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 3
                // vermelho: o dia tem pendência (tarefa não concluída num dia que já passou)
                color: cell.modelData.hasPending ? theme.palette.accent
                       : cell.modelData.hasImportant ? theme.palette.important : theme.palette.inkFaint
            }
            TapHandler { onTapped: agenda.selectDate(cell.modelData.iso) }
            HoverHandler { cursorShape: Qt.PointingHandCursor }
        }
    }

    // véu: mesma geometria da PaperSheet, por cima do conteúdo (a fita fica acima)
    SheetVeil {
        z: 1
        opacity: note.veil
        visible: note.veil > 0
        x: -28; y: -28
        width: note.width + 56; height: note.height + 56
        bleed: 28
        seedKey: "note.calendar"
    }
}
