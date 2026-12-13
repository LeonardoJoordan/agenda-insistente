import QtQuick
import PaperKit

// Post-it das pendentes: tarefas não concluídas de dias anteriores (inclusive os
// eventos longos). Abre pelo marcador vermelho da folha, no centro do app, com véu nas
// folhas (Main.qml), no padrão do bilhete "Próximas tarefas": agrupadas por dia,
// linha forte entre os dias e a data centrada no bloco.
//
// Em cada linha: a caixa conclui; com o mouse em cima, o relógio reagenda (outro
// dia e horário, no próprio post-it) e o × exclui (exclusão lógica). Embaixo, as
// ações em massa pedem um segundo clique para confirmar. Esc volta do reagendamento
// ou fecha; clicar fora fecha.
Item {
    id: pend
    property bool shown: false
    readonly property alias note: note
    visible: shown

    // reagendamento em andamento
    property string editId: ""
    property string editTitle: ""
    property string pickIso: ""
    property int viewY: 2026
    property int viewM: 0                 // 0–11, como no Date do JS

    PostItJitter { id: jit }       // nunca cai no mesmo lugar (theme.postit)
    function open() { editId = ""; confirmAction = ""; jit.shuffle(); shown = true }
    function close() { shown = false; editId = "" }

    function two(n) { return (n < 10 ? "0" : "") + n }
    function isoOf(d) { return d.getFullYear() + "-" + two(d.getMonth() + 1) + "-" + two(d.getDate()) }
    function dateOf(iso) { var p = iso.split("-"); return new Date(+p[0], +p[1] - 1, +p[2]) }
    function plusDays(iso, n) { var d = dateOf(iso); d.setDate(d.getDate() + n); return isoOf(d) }
    readonly property var months: ["JANEIRO", "FEVEREIRO", "MARÇO", "ABRIL", "MAIO", "JUNHO", "JULHO",
                                   "AGOSTO", "SETEMBRO", "OUTUBRO", "NOVEMBRO", "DEZEMBRO"]

    function startEdit(entry) {
        editId = entry.itemId
        editTitle = entry.title
        pickIso = agenda.todayIso
        var d = dateOf(pickIso)
        viewY = d.getFullYear(); viewM = d.getMonth()
        // já vem com o horário original: muitas vezes só a data muda
        times.editStart = entry.start; times.editEnd = entry.end
        times.showEnd = entry.end - entry.start > agenda.minutesPerLine   // evento longo: início e fim
        times.activeTime = 0
        note.forceActiveFocus()
    }
    function pick(iso) {
        pickIso = iso
        var d = dateOf(iso)
        viewY = d.getFullYear(); viewM = d.getMonth()
    }
    function shiftMonth(n) {
        var d = new Date(viewY, viewM + n, 1)
        viewY = d.getFullYear(); viewM = d.getMonth()
    }
    function confirmEdit() {
        var id = editId, iso = pickIso, st = times.editStart, en = times.editEnd
        editId = ""
        Qt.callLater(function() { agenda.reschedule(id, iso, st, en) })
    }
    // grade do mês em reagendamento: semana começa no domingo, como o calendário
    readonly property var monthCells: {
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

    // ações em massa: o 1º clique pede confirmação, o 2º (em até confirmMs) executa
    property string confirmAction: ""
    Timer { id: confirmTimer; interval: theme.pending.confirmMs; onTriggered: pend.confirmAction = "" }
    function bulk(which) {
        if (confirmAction !== which) { confirmAction = which; confirmTimer.restart(); return }
        confirmAction = ""
        confirmTimer.stop()
        Qt.callLater(function() {
            if (which === "done") agenda.completeAllPending()
            else agenda.bringAllPendingToday()
        })
    }

    // ações em massa (2º clique confirma)
    component BulkLink: MarkerAction {
        property string action: ""
        property string label: ""
        readonly property bool asking: pend.confirmAction === action
        text: asking ? "confirmar?" : label
        seedKey: "pending.bulk." + action
        areaName: "bulk." + action
        danger: asking
        marked: hovered || asking
        onClicked: pend.bulk(action)
    }
    MouseArea { anchors.fill: parent; onClicked: pend.close() }   // clicar fora fecha
    Shortcut {
        sequence: "Esc"
        enabled: pend.shown
        onActivated: pend.editId ? pend.editId = "" : pend.close()
    }

    Item {
        id: note
        objectName: "pendingNote"
        readonly property var maskMargins: ({ l: 16, t: 26, r: 22, b: 24 })
        readonly property real listY: 126
        readonly property real listBottom: note.height - 56
        readonly property real pitch: theme.layout.linePitch
        readonly property int lineCount: Math.floor((listBottom - listY) / pitch)
        width: theme.pending.noteW
        height: theme.pending.noteH
        anchors.centerIn: parent
        anchors.horizontalCenterOffset: jit.dx
        anchors.verticalCenterOffset: jit.dy

        MouseArea { anchors.fill: parent; onClicked: note.forceActiveFocus() }  // não fecha

        PaperSheet {
            shadow: theme.cardShadow
            x: -28; y: -28
            width: note.width + 56; height: note.height + 56
            bleed: 28
            fold: 34
            seedKey: "note.pending"
        }
        Tape {
            width: 150; height: 46
            anchors.horizontalCenter: parent.horizontalCenter
            y: -24
            angle: -1.4 + 2 * jit.da     // a fita também cai diferente
            seedKey: "tape.pending"
        }

        // ---------------------------------------------------------- lista
        Item {
            id: listView
            anchors.fill: parent
            visible: !pend.editId

            Text {
                textFormat: Text.PlainText
                text: "PENDENTES"
                anchors.horizontalCenter: parent.horizontalCenter
                y: 30
                font.family: theme.fonts.display
                font.pixelSize: 32
                font.bold: true
                color: theme.palette.ink
            }
            Text {
                textFormat: Text.PlainText
                anchors.horizontalCenter: parent.horizontalCenter
                y: 74
                text: agenda.pendingCount === 0 ? "TUDO EM DIA"
                      : agenda.pendingCount === 1 ? "1 DE DIAS ANTERIORES"
                      : agenda.pendingCount + " DE DIAS ANTERIORES"
                font.family: theme.fonts.display
                font.pixelSize: 20
                color: agenda.pendingCount ? theme.palette.accent : theme.palette.inkMuted
            }

            readonly property var dayMajors: {
                var m = [0], u = agenda.pending
                for (var i = 1; i < u.length; i++) if (u[i].firstOfDay) m.push(i)
                if (u.length > 0) m.push(u.length)
                return m
            }

            Flickable {
                id: flick
                objectName: "pendingList"
                x: 0; y: note.listY - 6
                width: note.width
                height: note.lineCount * note.pitch + 10
                clip: true
                contentHeight: Math.max(agenda.pending.length, note.lineCount) * note.pitch + 10
                interactive: contentHeight > height
                boundsBehavior: Flickable.StopAtBounds

                RuledLines {
                    x: 24; y: 2
                    width: note.width - 48
                    count: Math.max(agenda.pending.length, note.lineCount)
                    height: count * note.pitch + 8
                    pitch: note.pitch
                    majors: listView.dayMajors
                    minorInset: theme.layout.dateColumn
                    seedKey: "pending.rules"
                }

                Repeater {
                    model: agenda.pending
                    delegate: Item {
                        id: row
                        required property var modelData
                        required property int index
                        objectName: "pendingRow." + modelData.title
                        x: 30
                        y: 6 + index * note.pitch
                        width: note.width - 60
                        height: note.pitch
                        HoverHandler { id: rowHover }

                        Text {
                            textFormat: Text.PlainText
                            visible: row.modelData.firstOfDay
                            text: row.modelData.dateLabel
                            anchors.baseline: parent.top
                            anchors.baselineOffset: note.pitch * row.modelData.dayRows / 2 + digits.tightBoundingRect.height / 2
                            font.family: theme.fonts.body
                            font.pixelSize: theme.layout.hourSize
                            color: theme.palette.inkMuted
                        }
                        InkBox {
                            id: box
                            objectName: "pendingDone"
                            x: theme.layout.dateColumn - 6
                            width: theme.layout.boxSize; height: theme.layout.boxSize
                            anchors.bottom: parent.bottom
                            anchors.bottomMargin: theme.layout.baselineInset - 2
                            seedKey: "pending.box." + row.modelData.itemId
                            TapHandler {
                                onTapped: {
                                    var id = row.modelData.itemId
                                    Qt.callLater(function() { agenda.setDone(id, true) })
                                }
                            }
                            HoverHandler { cursorShape: Qt.PointingHandCursor }
                        }
                        InkMarker {
                            visible: row.modelData.important
                            x: titleText.x - 3
                            width: Math.min(titleText.contentWidth, titleText.width) + 6
                            height: Math.round(theme.layout.bodySize * 0.95)
                            anchors.bottom: parent.bottom
                            anchors.bottomMargin: theme.layout.baselineInset - Math.round(theme.layout.bodySize * 0.2)
                            customColor: prefs.markerColor
                            seedKey: "pending.marker." + row.modelData.itemId
                        }
                        Text {
                            textFormat: Text.PlainText
                            id: timeText
                            x: box.x + box.width + 6
                            anchors.baseline: parent.bottom
                            anchors.baselineOffset: -theme.layout.baselineInset
                            text: row.modelData.timeLabel
                            font.family: theme.fonts.body
                            font.pixelSize: theme.layout.lineTimeSize
                            color: theme.palette.inkMuted
                        }
                        Text {
                            textFormat: Text.PlainText
                            id: titleText
                            x: timeText.x + (timeText.text ? timeText.implicitWidth + 5 : 0)
                            width: (rowHover.hovered ? actions.x - 6 : parent.width) - x
                                   - (pendRepeat.visible ? pendRepeat.width + 4 : 0)
                            anchors.baseline: parent.bottom
                            anchors.baselineOffset: -theme.layout.baselineInset
                            elide: Text.ElideRight
                            text: row.modelData.title
                            font.family: theme.fonts.body
                            font.pixelSize: theme.layout.bodySize
                            color: theme.palette.ink
                        }
                        InkGlyph {      // dia perdido de uma tarefa que repete
                            id: pendRepeat
                            glyph: "repeat"
                            visible: !!row.modelData.recurring
                            width: theme.layout.repeatSize; height: theme.layout.repeatSize
                            x: titleText.x + Math.min(titleText.contentWidth, titleText.width) + 4
                            anchors.bottom: parent.bottom
                            anchors.bottomMargin: theme.layout.baselineInset - 3
                            seedKey: "pending.repeat." + row.modelData.itemId
                        }
                        Row {
                            id: actions
                            visible: rowHover.hovered
                            anchors.right: parent.right
                            anchors.bottom: parent.bottom
                            anchors.bottomMargin: theme.layout.baselineInset - 3
                            spacing: 6
                            InkGlyph {
                                id: reschedGlyph
                                objectName: "pendingReschedule"
                                glyph: "clock"
                                width: 16; height: 16
                                tone: reschedArea.containsMouse ? "ink" : "inkMuted"
                                seedKey: "pending.clock." + row.modelData.itemId
                                MouseArea {
                                    id: reschedArea
                                    anchors.fill: parent; anchors.margins: -3
                                    hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: pend.startEdit(row.modelData)
                                }
                            }
                            InkGlyph {
                                objectName: "pendingDelete"
                                glyph: "close"
                                width: 16; height: 16
                                tone: delArea.containsMouse ? "accent" : "inkMuted"
                                seedKey: "pending.del." + row.modelData.itemId
                                MouseArea {
                                    id: delArea
                                    anchors.fill: parent; anchors.margins: -3
                                    hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: {
                                        var id = row.modelData.itemId
                                        Qt.callLater(function() { agenda.deleteItem(id) })
                                    }
                                }
                            }
                        }
                    }
                }
            }
            TextMetrics { id: digits; font.family: theme.fonts.body; font.pixelSize: theme.layout.hourSize; text: "00/00" }

            BulkLink {
                visible: agenda.pendingCount > 0
                x: 30
                y: note.height - 48
                action: "done"
                label: "concluir todas"
            }
            BulkLink {
                visible: agenda.pendingCount > 0
                anchors.right: parent.right
                anchors.rightMargin: 46          // fora do canto dobrado
                y: note.height - 48
                action: "today"
                label: "todas para hoje"
            }
        }

        // ---------------------------------------------------- reagendar
        Item {
            id: editView
            anchors.fill: parent
            visible: pend.editId !== ""

            Text {
                textFormat: Text.PlainText
                text: "REAGENDAR"
                anchors.horizontalCenter: parent.horizontalCenter
                y: 30
                font.family: theme.fonts.display
                font.pixelSize: 32
                font.bold: true
                color: theme.palette.ink
            }
            Text {
                textFormat: Text.PlainText
                x: 30; width: parent.width - 60
                y: 76
                horizontalAlignment: Text.AlignHCenter
                elide: Text.ElideRight
                text: pend.editTitle
                font.family: theme.fonts.body
                font.pixelSize: 18
                color: theme.palette.inkMuted
            }

            // atalhos de data
            Row {
                anchors.horizontalCenter: parent.horizontalCenter
                y: 108
                spacing: 18
                Repeater {
                    model: [{ label: "hoje", days: 0 }, { label: "amanhã", days: 1 }, { label: "+1 semana", days: 7 }]
                    delegate: MarkerAction {
                        id: quick
                        required property var modelData
                        readonly property string iso: pend.plusDays(agenda.todayIso, modelData.days)
                        objectName: "quick." + modelData.label
                        text: modelData.label
                        font.pixelSize: 17
                        seedKey: "pending.quick." + modelData.days
                        marked: pend.pickIso === quick.iso || hovered
                        onClicked: pend.pick(quick.iso)
                    }
                }
            }

            // mês: ‹ DEZEMBRO 2026 ›
            readonly property real gridX: 52
            readonly property real cellW: (note.width - 2 * gridX) / 7
            readonly property real cellH: 21
            readonly property real gridY: 186
            InkArrow {
                direction: -1
                width: 22; height: 26
                x: editView.gridX - 4; y: 140
                seedKey: "pending.prevMonth"
                TapHandler { onTapped: pend.shiftMonth(-1) }
                HoverHandler { cursorShape: Qt.PointingHandCursor }
            }
            Text {
                textFormat: Text.PlainText
                anchors.horizontalCenter: parent.horizontalCenter
                y: 142
                text: pend.months[pend.viewM] + " " + pend.viewY
                font.family: theme.fonts.display
                font.pixelSize: 17
                font.bold: true
                color: theme.palette.ink
            }
            InkArrow {
                direction: 1
                width: 22; height: 26
                x: note.width - editView.gridX - 18; y: 140
                seedKey: "pending.nextMonth"
                TapHandler { onTapped: pend.shiftMonth(1) }
                HoverHandler { cursorShape: Qt.PointingHandCursor }
            }
            Repeater {
                model: ["D", "S", "T", "Q", "Q", "S", "S"]
                delegate: Text {
                    textFormat: Text.PlainText
                    required property string modelData
                    required property int index
                    x: editView.gridX + index * editView.cellW
                    y: 166
                    width: editView.cellW
                    horizontalAlignment: Text.AlignHCenter
                    text: modelData
                    font.family: theme.fonts.display
                    font.pixelSize: 13
                    font.bold: true
                    color: theme.palette.inkMuted
                }
            }
            Repeater {
                model: pend.monthCells
                delegate: Item {
                    id: dayCell
                    required property string modelData
                    required property int index
                    readonly property bool past: modelData !== "" && modelData < agenda.todayIso
                    objectName: "day." + modelData
                    x: editView.gridX + (index % 7) * editView.cellW
                    y: editView.gridY + Math.floor(index / 7) * editView.cellH
                    width: editView.cellW
                    height: editView.cellH
                    visible: modelData !== ""
                    Highlight {
                        visible: dayCell.modelData === pend.pickIso
                        anchors.fill: parent
                        anchors.margins: 2
                        seedKey: "pending.pick." + dayCell.modelData
                    }
                    HandCircle {
                        visible: dayCell.modelData === agenda.todayIso
                        anchors.centerIn: parent
                        width: editView.cellH * 1.25; height: editView.cellH * 1.1
                        seedKey: "pending.today." + dayCell.modelData
                    }
                    Text {
                        textFormat: Text.PlainText
                        anchors.centerIn: parent
                        text: dayCell.modelData ? +dayCell.modelData.slice(8) : ""
                        font.family: theme.fonts.body
                        font.pixelSize: 15
                        color: dayCell.past ? theme.palette.inkFaint : theme.palette.ink
                    }
                    TapHandler { enabled: !dayCell.past; onTapped: pend.pick(dayCell.modelData) }
                    HoverHandler { cursorShape: dayCell.past ? Qt.ArrowCursor : Qt.PointingHandCursor }
                }
            }

            // horário: o mesmo ajuste do post-it da lupa (evento longo: início e fim)
            Row {
                anchors.horizontalCenter: parent.horizontalCenter
                y: note.height - 112
                spacing: 10
                Text {
                    textFormat: Text.PlainText
                    visible: !times.showEnd           // "às 14:00"; intervalo fica sem prefixo
                    anchors.verticalCenter: times.verticalCenter
                    anchors.verticalCenterOffset: 2
                    text: "às"
                    font.family: theme.fonts.body
                    font.pixelSize: 18
                    color: theme.palette.inkMuted
                }
                TimeRange {
                    id: times
                    objectName: "pendingRange"
                    fontSize: 28
                    seedKey: "pending"
                    onAccepted: { times.activeTime = 0; note.forceActiveFocus() }
                    onFocusLeft: times.activeTime = 0
                }
            }

            MarkerAction {
                objectName: "pendingBack"
                seedKey: "pending.back"
                x: 30
                y: note.height - 48
                text: "voltar"
                onClicked: pend.editId = ""
            }
            MarkerAction {
                areaName: "pendingConfirm"
                seedKey: "pending.confirm"
                anchors.right: parent.right
                anchors.rightMargin: 46          // fora do canto dobrado
                y: note.height - 48
                text: "reagendar"
                onClicked: pend.confirmEdit()
            }
        }
    }
}
