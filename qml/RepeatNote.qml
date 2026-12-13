import QtQuick
import PaperKit

// Post-it "Repetir" (pedido do usuário): escolher como a tarefa se repete, e a
// agenda calcula os dias sozinha. Abre pelo ↻ da tarefa, no centro do app, com véu
// nas folhas (Main.qml), no padrão dos outros post-its.
//
// Opções: não repetir, todo dia, a cada N dias, dias da semana, todo mês no dia X,
// todo ano. Termina: nunca, depois de N vezes ou numa data. Numa tarefa que já
// repete, a regra nova vale a partir do dia clicado; "não repetir" para daqui em
// diante (este dia fica como tarefa avulsa).
// "salvar" ou Enter grava; "cancelar", Esc ou clicar fora desistem.
Item {
    id: rn
    property bool shown: false
    readonly property alias note: note
    visible: shown

    property string itemId: ""
    property string title: ""
    property string dayIso: ""            // o dia clicado: a regra vale a partir dele
    property bool wasRepeating: false
    property string error: ""

    // escolha em andamento
    property int option: 0                // 0 não, 1 todo dia, 2 a cada N dias, 3 semana, 4 mês, 5 ano
    property int every: 15
    property var weekdays: [false, false, false, false, false, false, false]   // 0 = segunda
    property int monthDay: 1
    property int endMode: 0               // 0 nunca, 1 vezes, 2 data
    property int count: 10
    property int untilD: 1
    property int untilM: 1
    property int untilY: 2027

    function two(n) { return (n < 10 ? "0" : "") + n }
    function dateOf(iso) { var p = iso.split("-"); return new Date(+p[0], +p[1] - 1, +p[2]) }
    function daysIn(y, m) { return new Date(y, m, 0).getDate() }   // m: 1–12
    readonly property var dayDate: dayIso ? dateOf(dayIso) : new Date()
    readonly property string dayLabel: two(dayDate.getDate()) + "/" + two(dayDate.getMonth() + 1)

    PostItJitter { id: jit }       // nunca cai no mesmo lugar (theme.postit)
    function open(id) {
        jit.shuffle()
        var info = agenda.repeatInfo(id)
        if (!info.itemId) return
        itemId = info.itemId
        title = info.title
        dayIso = info.date
        error = ""
        var d = dateOf(dayIso), r = info.rule || {}
        wasRepeating = !!r.freq
        // padrões tirados do dia clicado
        var wd = [false, false, false, false, false, false, false]
        wd[(d.getDay() + 6) % 7] = true
        weekdays = wd
        monthDay = d.getDate()
        every = 15
        endMode = 0
        count = 10
        var u = new Date(d.getFullYear(), d.getMonth() + 1, d.getDate())
        untilD = u.getDate(); untilM = u.getMonth() + 1; untilY = u.getFullYear()
        option = 0
        if (r.freq === "daily") {
            option = r.interval > 1 ? 2 : 1
            if (r.interval > 1) every = r.interval
        } else if (r.freq === "weekly") {
            option = 3
            wd = [false, false, false, false, false, false, false]
            for (var i = 0; i < r.weekdays.length; i++) wd[r.weekdays[i]] = true
            weekdays = wd
        } else if (r.freq === "monthly") {
            option = 4; monthDay = r.month_day
        } else if (r.freq === "yearly") {
            option = 5
        } else if (r.freq === "dates") {
            // repetição criada no Google que a agenda não sabe refazer: só lá se muda a regra
            error = "Repetição criada no Google Agenda (" + (r.text || "regra do Google")
                  + "): para mudar a regra, mude lá."
        }
        if (r.count) { endMode = 1; count = r.count }
        else if (r.until) {
            endMode = 2
            var ud = dateOf(r.until)
            untilD = ud.getDate(); untilM = ud.getMonth() + 1; untilY = ud.getFullYear()
        }
        shown = true
        note.forceActiveFocus()
    }
    function close() { shown = false }
    function toggleDay(i) { var w = weekdays.slice(); w[i] = !w[i]; weekdays = w }
    function save() {
        if (option === 0 && !wasRepeating) { close(); return }
        var rule = {}
        if (option === 1) rule = { freq: "daily", interval: 1 }
        else if (option === 2) rule = { freq: "daily", interval: every }
        else if (option === 3) {
            var days = []
            for (var i = 0; i < 7; i++) if (weekdays[i]) days.push(i)
            if (!days.length) { error = "Escolha pelo menos um dia da semana."; return }
            rule = { freq: "weekly", weekdays: days }
        } else if (option === 4) rule = { freq: "monthly", month_day: monthDay }
        else if (option === 5) rule = { freq: "yearly" }
        if (option !== 0) {
            if (endMode === 1) rule.count = count
            else if (endMode === 2) rule.until = untilY + "-" + two(untilM) + "-" + two(Math.min(untilD, daysIn(untilY, untilM)))
        }
        var id = itemId, err = agenda.setRepeat(id, rule)
        if (err) { error = err; return }
        close()
    }

    MouseArea { anchors.fill: parent; onClicked: rn.close() }   // clicar fora desiste
    Shortcut { sequence: "Esc"; enabled: rn.shown; onActivated: rn.close() }

    // linha de opção: caixa (marcada = escolhida) + conteúdo
    component Choice: Item {
        id: ch
        property int which: 0
        property bool group: true          // false: escolha de "termina"
        property bool on: group ? rn.option === which : rn.endMode === which
        property bool dim: false
        default property alias content: body.data
        width: note.width - 60
        height: theme.repeat.rowH
        opacity: dim ? 0.4 : 1
        InkBox {
            objectName: (ch.group ? "opt." : "end.") + ch.which
            width: theme.layout.boxSize; height: theme.layout.boxSize
            anchors.verticalCenter: parent.verticalCenter
            checked: ch.on
            seedKey: "repeat." + (ch.group ? "opt." : "end.") + ch.which
            TapHandler { enabled: !ch.dim; onTapped: ch.group ? rn.option = ch.which : rn.endMode = ch.which }
            HoverHandler { cursorShape: Qt.PointingHandCursor }
        }
        Row {
            id: body
            x: theme.layout.boxSize + 10
            anchors.verticalCenter: parent.verticalCenter
            spacing: 6
        }
    }
    component Label: Text {
        textFormat: Text.PlainText
        property int pick: -1               // clicar no texto escolhe a opção
        property bool endPick: false
        anchors.verticalCenter: parent ? parent.verticalCenter : undefined
        font.family: theme.fonts.body
        font.pixelSize: theme.repeat.textSize
        color: theme.palette.ink
        MouseArea {
            anchors.fill: parent
            enabled: parent.pick >= 0
            cursorShape: Qt.PointingHandCursor
            onClicked: parent.endPick ? rn.endMode = parent.pick : rn.option = parent.pick
        }
    }

    Item {
        id: note
        objectName: "repeatNote"
        readonly property var maskMargins: ({ l: 16, t: 26, r: 22, b: 24 })
        width: theme.repeat.noteW
        height: theme.repeat.noteH
        anchors.centerIn: parent
        anchors.horizontalCenterOffset: jit.dx
        anchors.verticalCenterOffset: jit.dy
        Keys.onReturnPressed: rn.save()
        Keys.onEnterPressed: rn.save()

        MouseArea { anchors.fill: parent; onClicked: note.forceActiveFocus() }  // não fecha

        PaperSheet {
            shadow: theme.cardShadow
            x: -28; y: -28
            width: note.width + 56; height: note.height + 56
            bleed: 28
            fold: 34
            seedKey: "note.repeat"
        }
        Tape {
            width: 150; height: 46
            anchors.horizontalCenter: parent.horizontalCenter
            y: -24
            angle: 0.8 + 2 * jit.da     // a fita também cai diferente
            seedKey: "tape.repeat"
        }

        Text {
            textFormat: Text.PlainText
            text: "REPETIR"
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
            y: 74
            horizontalAlignment: Text.AlignHCenter
            elide: Text.ElideRight
            text: rn.title
            font.family: theme.fonts.body
            font.pixelSize: 18
            color: theme.palette.inkMuted
        }
        Text {
            textFormat: Text.PlainText
            anchors.horizontalCenter: parent.horizontalCenter
            y: 98
            text: rn.wasRepeating ? "a mudança vale a partir de " + rn.dayLabel
                                  : "a partir de " + rn.dayLabel
            font.family: theme.fonts.body
            font.pixelSize: 15
            color: theme.palette.inkMuted
        }

        Column {
            x: 30; y: theme.repeat.optionsY
            Choice { which: 0; Label { text: rn.wasRepeating ? "não repetir mais" : "não repetir"; pick: 0 } }
            Choice { which: 1; Label { text: "todo dia"; pick: 1 } }
            Choice {
                which: 2
                Label { text: "a cada"; pick: 2 }
                NumberField {
                    objectName: "every"
                    anchors.verticalCenter: parent.verticalCenter
                    value: rn.every; minValue: 2; maxValue: 365
                    seedKey: "repeat.every"
                    onEdited: (v) => { rn.every = v; rn.option = 2 }
                }
                Label { text: "dias"; pick: 2 }
            }
            Choice {
                which: 3
                Label { text: "na semana:"; pick: 3 }
                Repeater {
                    // ordem do calendário (domingo primeiro); índices com 0 = segunda
                    model: [{ l: "D", d: 6 }, { l: "S", d: 0 }, { l: "T", d: 1 }, { l: "Q", d: 2 },
                            { l: "Q", d: 3 }, { l: "S", d: 4 }, { l: "S", d: 5 }]
                    delegate: Item {
                        id: wd
                        required property var modelData
                        objectName: "weekday." + modelData.d
                        readonly property bool on: rn.weekdays[modelData.d]
                        width: theme.repeat.dayW; height: theme.repeat.rowH
                        anchors.verticalCenter: parent ? parent.verticalCenter : undefined
                        InkMarker {        // escolhido = marca-texto, como nas outras escolhas
                            visible: wd.on
                            anchors.horizontalCenter: parent.horizontalCenter
                            anchors.verticalCenter: parent.verticalCenter
                            anchors.verticalCenterOffset: 2
                            width: theme.repeat.dayW - 2; height: Math.round(theme.repeat.dayW * 0.7)
                            customColor: prefs.markerColor
                            seedKey: "repeat.day." + wd.modelData.d
                        }
                        Text {
                            textFormat: Text.PlainText
                            anchors.centerIn: parent
                            text: wd.modelData.l
                            font.family: theme.fonts.display
                            font.pixelSize: 16
                            font.bold: wd.on
                            color: wd.on ? theme.palette.ink : theme.palette.inkMuted
                        }
                        TapHandler { onTapped: { rn.toggleDay(wd.modelData.d); rn.option = 3 } }
                        HoverHandler { cursorShape: Qt.PointingHandCursor }
                    }
                }
            }
            Choice {
                which: 4
                Label { text: "todo mês no dia"; pick: 4 }
                NumberField {
                    objectName: "monthDay"
                    anchors.verticalCenter: parent.verticalCenter
                    value: rn.monthDay; minValue: 1; maxValue: 31
                    seedKey: "repeat.monthDay"
                    onEdited: (v) => { rn.monthDay = v; rn.option = 4 }
                }
            }
            Choice { which: 5; Label { text: "todo ano em " + rn.dayLabel; pick: 5 } }
        }

        Text {
            textFormat: Text.PlainText
            x: 30; y: theme.repeat.endY
            text: "termina"
            font.family: theme.fonts.display
            font.pixelSize: 20
            font.bold: true
            color: rn.option === 0 ? theme.palette.inkFaint : theme.palette.inkMuted
        }
        Column {
            x: 30; y: theme.repeat.endY + 30
            Choice { which: 0; group: false; dim: rn.option === 0; Label { text: "nunca"; pick: 0; endPick: true } }
            Choice {
                which: 1; group: false; dim: rn.option === 0
                Label { text: "depois de"; pick: 1; endPick: true }
                NumberField {
                    objectName: "count"
                    anchors.verticalCenter: parent.verticalCenter
                    enabled: rn.option !== 0
                    value: rn.count; minValue: 1; maxValue: 999
                    seedKey: "repeat.count"
                    onEdited: (v) => { rn.count = v; rn.endMode = 1 }
                }
                Label { text: "vezes"; pick: 1; endPick: true }
            }
            Choice {
                which: 2; group: false; dim: rn.option === 0
                Label { text: "em"; pick: 2; endPick: true }
                NumberField {
                    objectName: "untilD"
                    anchors.verticalCenter: parent.verticalCenter
                    enabled: rn.option !== 0
                    value: Math.min(rn.untilD, rn.daysIn(rn.untilY, rn.untilM))
                    minValue: 1; maxValue: rn.daysIn(rn.untilY, rn.untilM); digits: 2
                    seedKey: "repeat.untilD"
                    onEdited: (v) => { rn.untilD = v; rn.endMode = 2 }
                }
                Label { text: "/" }
                NumberField {
                    objectName: "untilM"
                    anchors.verticalCenter: parent.verticalCenter
                    enabled: rn.option !== 0
                    value: rn.untilM; minValue: 1; maxValue: 12; digits: 2
                    seedKey: "repeat.untilM"
                    onEdited: (v) => { rn.untilM = v; rn.endMode = 2 }
                }
                Label { text: "/" }
                NumberField {
                    objectName: "untilY"
                    anchors.verticalCenter: parent.verticalCenter
                    enabled: rn.option !== 0
                    value: rn.untilY; minValue: rn.dayDate.getFullYear(); maxValue: rn.dayDate.getFullYear() + 20
                    seedKey: "repeat.untilY"
                    onEdited: (v) => { rn.untilY = v; rn.endMode = 2 }
                }
            }
        }

        Text {
            textFormat: Text.PlainText
            objectName: "repeatError"
            visible: rn.error !== ""
            x: 30; width: parent.width - 60
            y: note.height - 80
            wrapMode: Text.WordWrap
            text: rn.error
            font.family: theme.fonts.body
            font.pixelSize: 15
            color: theme.palette.accent
        }
        MarkerAction {
            objectName: "repeatCancel"
            seedKey: "repeat.cancel"
            markerColor: theme.erase.dangerMarker
            x: 30
            y: note.height - 48
            text: "cancelar"
            onClicked: rn.close()
        }
        MarkerAction {
            areaName: "repeatSave"
            seedKey: "repeat.save"
            markerColor: theme.palette.marker
            anchors.right: parent.right
            anchors.rightMargin: 46          // fora do canto dobrado
            y: note.height - 48
            text: "salvar"
            onClicked: rn.save()
        }
    }
}
