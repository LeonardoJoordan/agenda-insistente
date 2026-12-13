import QtQuick
import PaperKit

// Bilhete das próximas tarefas importantes. O canto dobrado redimensiona o app.
Item {
    id: note
    property real veil: 0          // 0–1: véu branco por cima (post-it da lupa aberto)
    readonly property var maskMargins: ({ l: 16, t: 26, r: 22, b: 24 })
    readonly property real listY: 126
    // a mesma altura de linha da agenda (Main.qml liga à pauta da folha): mudou a faixa
    // do dia ou as linhas por hora, o bilhete acompanha (2026-12-12, pedido do usuário)
    property real pitch: theme.layout.linePitch
    readonly property bool showAll: prefs.upcomingMode === "all"
    readonly property int lineCount: Math.floor((note.height - listY - 40) / pitch)

    PaperSheet {
        x: -28; y: -28
        width: note.width + 56; height: note.height + 56
        bleed: 28
        fold: 34
        seedKey: "note.upcoming"
    }
    SheetGrip { anchors.fill: parent }

    Tape {
        width: 150; height: 46
        anchors.horizontalCenter: parent.horizontalCenter
        y: -24
        angle: 1.8
        seedKey: "tape.upcoming"
        z: 2
        veil: note.veil * theme.zoom.veilOpacity
    }

    Text {
        textFormat: Text.PlainText
        id: heading
        text: "PRÓXIMAS TAREFAS"
        anchors.horizontalCenter: parent.horizontalCenter
        y: 30
        font.family: theme.fonts.title
        font.pixelSize: theme.layout.upcomingTitleSize
        color: theme.palette.title
    }
    // "TODAS | ✱ IMPORTANTES": escolher no próprio bilhete (1.1.0, pedido do usuário; antes
    // ficava em Preferências → Agenda). A escolhida ganha duas passadas de marca-texto.
    Row {
        anchors.horizontalCenter: parent.horizontalCenter
        y: theme.layout.upcomingSubtitleY
        spacing: theme.layout.upcomingModeGap
        Repeater {
            model: [{ value: "all", label: "TODAS", tip: "Mostrar todas as próximas tarefas" },
                    { value: "important", label: "IMPORTANTES", tip: "Mostrar só as importantes (✱)" }]
            delegate: Item {
                id: mode
                required property var modelData
                readonly property bool picked: prefs.upcomingMode === modelData.value
                objectName: "upcoming." + modelData.value
                width: modeRow.width
                height: modeRow.height
                MarkerScrub {
                    visible: mode.picked
                    z: -1
                    readonly property real over: theme.scrub.overshoot * modeRow.width
                    x: -over
                    width: modeRow.width + 2 * over
                    y: modeRow.height * 0.04
                    height: modeRow.height * 0.96
                    customColor: prefs.markerColor
                    seedKey: "upcoming.mode." + mode.modelData.value
                }
                Row {
                    id: modeRow
                    spacing: 4
                    InkStar {
                        visible: mode.modelData.value === "important"
                        width: 22; height: 22; active: true; seedKey: "upcoming.star"
                        anchors.verticalCenter: parent.verticalCenter
                    }
                    Text {
                        textFormat: Text.PlainText
                        text: mode.modelData.label
                        font.family: theme.fonts.display
                        font.pixelSize: 20
                        color: mode.picked || modeArea.containsMouse ? theme.palette.ink : theme.palette.inkMuted
                    }
                }
                MouseArea {
                    id: modeArea
                    anchors.fill: parent
                    anchors.margins: -6
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onContainsMouseChanged: containsMouse ? hoverTip.show(mode, mode.modelData.tip) : hoverTip.hide(mode)
                    onClicked: prefs.upcomingMode = mode.modelData.value
                }
            }
        }
    }

    // Linhas fortes nas divisas entre dias (como as horas na agenda);
    // dentro do dia, linhas finas a partir da coluna das datas.
    readonly property var dayMajors: {
        var m = [0], u = agenda.upcoming
        for (var i = 1; i < u.length; i++) if (u[i].firstOfDay) m.push(i)
        if (u.length > 0) m.push(u.length)
        return m
    }
    Binding { target: agenda; property: "upcomingLimit"; value: note.lineCount }

    RuledLines {
        x: 24; y: note.listY - 4
        width: note.width - 48
        height: note.lineCount * note.pitch + 8
        count: note.lineCount
        pitch: note.pitch
        majors: note.dayMajors
        minorInset: theme.layout.dateColumn
        seedKey: "upcoming.rules"
    }

    Repeater {
        model: agenda.upcoming
        delegate: Item {
            id: entry
            required property var modelData
            required property int index
            x: 30
            y: note.listY + index * note.pitch
            width: note.width - 60
            height: note.pitch
            Text {
                textFormat: Text.PlainText
                visible: entry.modelData.firstOfDay
                text: entry.modelData.dateLabel
                // centrada no bloco do dia, como a hora no bloco da hora
                anchors.baseline: parent.top
                anchors.baselineOffset: note.pitch * entry.modelData.dayRows / 2 + digits.tightBoundingRect.height / 2
                font.family: theme.fonts.body
                font.pixelSize: theme.layout.hourSize
                color: theme.palette.inkMuted
            }
            // "06:30 – Evento": cada linha da agenda vale meia hora
            Text {
                textFormat: Text.PlainText
                id: timeText
                x: theme.layout.dateColumn
                anchors.baseline: parent.bottom
                anchors.baselineOffset: -theme.layout.baselineInset
                text: entry.modelData.timeLabel ? entry.modelData.timeLabel + " –" : ""
                font.family: theme.fonts.body
                font.pixelSize: theme.layout.bodySize
                color: theme.palette.inkMuted
            }
            InkMarker {     // no modo "todas", as importantes ganham o marca-texto
                visible: note.showAll && entry.modelData.important
                x: titleText.x - 3
                width: Math.min(titleText.contentWidth, titleText.width) + 6
                height: Math.round(theme.layout.bodySize * 0.95)
                anchors.bottom: parent.bottom
                anchors.bottomMargin: theme.layout.baselineInset - Math.round(theme.layout.bodySize * 0.2)
                customColor: prefs.markerColor
                seedKey: "upcoming.marker." + entry.modelData.iso + "." + entry.index
            }
            Text {
                textFormat: Text.PlainText
                id: titleText
                x: timeText.x + (timeText.text ? timeText.implicitWidth + 5 : 0)
                width: parent.width - x - (repeatMark.visible ? repeatMark.width + 4 : 0)
                       - (gMark.visible ? gMark.width + 4 : 0)
                anchors.baseline: parent.bottom
                anchors.baselineOffset: -theme.layout.baselineInset
                elide: Text.ElideRight
                text: entry.modelData.title
                font.family: theme.fonts.body
                font.pixelSize: theme.layout.bodySize
                color: theme.palette.ink
            }
            InkGlyph {      // tarefa que repete (aparece só a próxima vez de cada uma)
                id: repeatMark
                glyph: "repeat"
                visible: !!entry.modelData.recurring
                width: theme.layout.repeatSize; height: theme.layout.repeatSize
                x: titleText.x + Math.min(titleText.contentWidth, titleText.width) + 4
                anchors.bottom: parent.bottom
                anchors.bottomMargin: theme.layout.baselineInset - 3
                seedKey: "upcoming.repeat." + entry.modelData.iso + "." + entry.index
            }
            InkGlyph {      // evento do Google Agenda: ponto na cor da agenda dele
                id: gMark
                glyph: "dot"
                visible: !!entry.modelData.readonly
                width: theme.google.dotSize; height: theme.google.dotSize
                x: titleText.x + Math.min(titleText.contentWidth, titleText.width) + 5
                anchors.bottom: parent.bottom
                anchors.bottomMargin: theme.layout.baselineInset
                customColor: entry.modelData.color || theme.google.dotFallback
                seedKey: "upcoming.g." + entry.modelData.iso + "." + entry.index
            }
            TapHandler { onTapped: agenda.selectDate(entry.modelData.iso) }
            HoverHandler { cursorShape: Qt.PointingHandCursor }
        }
    }
    TextMetrics { id: digits; font.family: theme.fonts.body; font.pixelSize: theme.layout.hourSize; text: "00/00" }

    // Aviso discreto logo acima da primeira linha forte, sem invadir a pauta.
    Text {
        textFormat: Text.PlainText
        visible: agenda.upcoming.length === 0
        x: 30
        anchors.baseline: parent.top
        anchors.baselineOffset: note.listY - 5
        text: note.showAll ? "Nenhuma tarefa nos próximos dias"
                           : "Nenhuma tarefa importante próxima — marque uma com ✱"
        font.family: theme.fonts.body
        font.pixelSize: theme.layout.hintSize
        color: theme.palette.accent
    }

    // Canto dobrado: arrastar muda a escala do app inteiro.
    MouseArea {
        id: resizeGrip
        width: 42; height: 42
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        cursorShape: Qt.SizeFDiagCursor
        property point g0
        property real s0
        onPressed: (m) => { g0 = mapToGlobal(m.x, m.y); s0 = shell.scale }
        onPositionChanged: (m) => {
            var g = mapToGlobal(m.x, m.y)
            var ds = ((g.x - g0.x) / theme.layout.canvasW + (g.y - g0.y) / theme.layout.canvasH) / 2
            shell.scale = s0 + ds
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
        fold: 34
        seedKey: "note.upcoming"
    }
}
