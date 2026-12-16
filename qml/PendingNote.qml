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

    PostItJitter { id: jit }       // nunca cai no mesmo lugar (theme.postit)
    function open() { editId = ""; confirmAction = ""; jit.shuffle(); shown = true }
    function close() { shown = false; editId = "" }

    function startEdit(entry) {
        editId = entry.itemId
        editTitle = entry.title
        month.show(agenda.todayIso)
        // já vem com o horário original: muitas vezes só a data muda
        times.editStart = entry.start; times.editEnd = entry.end
        times.showEnd = entry.end - entry.start > agenda.lineLimit   // evento longo: início e fim
        times.activeTime = 0
        note.forceActiveFocus()
    }
    function confirmEdit() {
        var id = editId, iso = month.pickIso, st = times.editStart, en = times.editEnd
        editId = ""
        Qt.callLater(function() { agenda.reschedule(id, iso, st, en) })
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

            MiniMonth {
                id: month
                x: 52; y: 108
                width: note.width - 104
                seedKey: "pending"
            }

            // horário: o mesmo ajuste da ficha (evento longo: início e fim)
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
