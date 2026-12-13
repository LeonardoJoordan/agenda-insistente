import QtQuick
import PaperKit

// Post-it da lupa: o texto inteiro de uma tarefa que não coube na linha. Segue o
// bilhete das próximas tarefas (papel, fita, canto dobrado, título grande e
// subtítulo); abre no centro do app e as folhas ganham um véu branco (Main.qml).
//
// Editável: o título é "início – fim" (tarefa de uma linha: só o início); clicar num dos horários ativa o ajuste de
// hora e minutos (TimeField: setas, roda do mouse, ↑/↓), sem digitar. Cada um
// muda só a si mesmo; o fim fica sempre depois do início. Clicar no texto edita
// o texto. Enter ou clicar em outro lugar grava; Esc desfaz a edição (sem edição,
// fecha). Apagar o texto todo apaga a tarefa. Clicar fora grava e fecha.
// Tarefa que repete: abrir só lê; o primeiro clique no texto ou no horário pergunta
// "só este dia / este e os próximos" (ScopeAsk) e a resposta vale até fechar.
// Evento do Google Agenda: só leitura (mão única). O título diz quando acontece, em
// horário de Brasília, inclusive o que não coube no lugar (fora da faixa do dia, vários dias),
// e embaixo vêm a agenda de origem e o local.
Item {
    id: zoom
    property bool shown: false
    property string itemId: ""
    property string text: ""
    property bool important: false
    property bool recurring: false
    property string scope: ""            // "" = ainda não perguntou
    property bool readonly: false        // Google Agenda
    property string when: ""
    property string calendar: ""
    property string location: ""
    property string color: ""
    // intervalo gravado (minutos desde as 00:00); o ajuste fica em `times`
    property int start: 0
    property int end: 30
    readonly property alias note: note
    visible: shown

    function load() {
        var info = agenda.itemInfo(itemId)
        if (!info.itemId) { shown = false; return }      // apagada
        itemId = info.itemId                 // um dia de série ganha id ao ser gravado
        text = info.title; important = info.important; recurring = !!info.recurring
        start = info.start; end = info.end
        readonly = !!info.readonly
        when = info.when || ""; calendar = info.calendar || ""
        location = info.location || ""; color = info.color || ""
        times.editStart = start; times.editEnd = end
        times.showEnd = end - start > agenda.minutesPerLine   // uma linha só: só o início
        textEdit.text = text
    }
    PostItJitter { id: jit }       // nunca cai no mesmo lugar (theme.postit)
    function open(id) {
        jit.shuffle()
        itemId = id
        scope = ""
        times.activeTime = 0
        load()
        shown = true
    }
    function close() {
        commitTime(); commitText()
        shown = false
    }
    function commitTime() {
        times.activeTime = 0
        if (!shown || readonly || (times.editStart === start && times.editEnd === end)) return
        agenda.setItemTimes(itemId, times.editStart, times.editEnd, zoom.scope || "day")
        load()
    }
    function revertTime() {
        times.editStart = start; times.editEnd = end; times.activeTime = 0
        note.forceActiveFocus()
    }
    function commitText() {
        var t = textEdit.text.trim()
        if (!shown || readonly || t === text) return
        agenda.setItemTitle(itemId, t, zoom.scope || "day")   // vazio apaga; "15:00 x" no começo move
        load()
    }

    MouseArea { anchors.fill: parent; onClicked: zoom.close() }   // clicar fora fecha
    Shortcut {
        sequence: "Esc"
        enabled: zoom.shown
        onActivated: {
            if (zoom.readonly) zoom.close()          // nada para desfazer
            else if (times.activeTime) zoom.revertTime()
            else if (textEdit.activeFocus) { textEdit.text = zoom.text; textEdit.focus = false }
            else zoom.close()
        }
    }

    Item {
        id: note
        objectName: "zoomNote"
        readonly property var maskMargins: ({ l: 16, t: 26, r: 22, b: 24 })
        readonly property real listY: zoom.readonly ? 166 : 148   // leitura: espaço para a origem
        // pauta na altura natural da linha da fonte (~18,9 px, a agenda usa 18,4):
        // assim o texto editado, que quebra sozinho, pousa sempre nas linhas
        readonly property real pitch: fm.lineSpacing
        readonly property int lineCount: Math.floor((note.height - listY - 40) / pitch)
        width: theme.layout.zoomW
        height: theme.layout.zoomH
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
            seedKey: "note.zoom"
        }
        Tape {
            width: 150; height: 46
            anchors.horizontalCenter: parent.horizontalCenter
            y: -24
            angle: 1.2 + 2 * jit.da     // a fita também cai diferente
            seedKey: "tape.zoom"
        }

        // "início – fim" como título do bilhete: clique num horário para ajustar
        TimeRange {
            id: times
            objectName: "zoomRange"
            visible: !zoom.readonly
            anchors.horizontalCenter: parent.horizontalCenter
            y: 42
            seedKey: "zoom"
            onAccepted: zoom.commitTime()
            onFocusLeft: zoom.commitTime()
        }
        // só leitura: quando acontece, sem ajuste (cabe na largura do bilhete)
        Text {
            textFormat: Text.PlainText
            objectName: "zoomWhen"
            visible: zoom.readonly
            anchors.horizontalCenter: parent.horizontalCenter
            y: 42
            width: note.width - 40
            height: 50
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            fontSizeMode: Text.Fit
            minimumPixelSize: 16
            text: zoom.when
            font.family: theme.fonts.display
            font.pixelSize: 32
            color: theme.palette.title
        }
        MouseArea {                         // tarefa que repete: pergunta antes de ajustar
            objectName: "zoomTimeGuard"
            anchors.fill: times
            anchors.margins: -10
            enabled: zoom.recurring && zoom.scope === ""
            visible: enabled
            cursorShape: Qt.PointingHandCursor
            onPressed: scopeAsk.ask(times, function(sc) { zoom.scope = sc; times.activate(1, 0) })
        }

        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            y: 102
            spacing: 4
            InkStar {
                visible: zoom.important
                width: 24; height: 24; active: true; seedKey: "zoom.star"
                anchors.verticalCenter: parent.verticalCenter
            }
            Text {
                textFormat: Text.PlainText
                text: agenda.dayTitle
                font.family: theme.fonts.display
                font.pixelSize: 20
                color: theme.palette.inkMuted
            }
        }

        // de onde veio: "● Google Agenda · Trabalho"
        Row {
            visible: zoom.readonly
            anchors.horizontalCenter: parent.horizontalCenter
            y: 134
            spacing: 5
            InkGlyph {
                glyph: "dot"
                width: theme.google.dotSize; height: theme.google.dotSize
                anchors.verticalCenter: parent.verticalCenter
                customColor: zoom.color || theme.google.dotFallback
                seedKey: "zoom.dot"
            }
            Text {
                textFormat: Text.PlainText
                objectName: "zoomSource"
                text: "Google Agenda" + (zoom.calendar ? " · " + zoom.calendar : "")
                width: Math.min(implicitWidth, note.width - 70)
                elide: Text.ElideRight
                font.family: theme.fonts.body
                font.pixelSize: theme.google.infoSize
                color: theme.palette.inkMuted
            }
        }

        RuledLines {
            x: 24; y: note.listY - 4
            width: note.width - 48
            count: note.lineCount
            height: note.lineCount * note.pitch + 8
            pitch: note.pitch
            majors: [0, note.lineCount]
            seedKey: "zoom.rules"
        }
        FontMetrics { id: fm; font: textEdit.font }

        // o texto corre sobre a pauta; clique para editar
        TextEdit {
            id: textEdit
            objectName: "zoomText"
            x: 30
            width: note.width - 60
            anchors.baseline: parent.top
            anchors.baselineOffset: note.listY + note.pitch - theme.layout.baselineInset
            wrapMode: TextEdit.Wrap
            font.family: theme.fonts.body
            font.pixelSize: theme.layout.bodySize
            color: theme.palette.ink
            selectionColor: theme.palette.highlight
            selectedTextColor: theme.palette.ink
            selectByMouse: true
            // mesmo limite das linhas da agenda (TextInput.maximumLength)
            onTextChanged: if (length > 120) remove(120, length)
            Keys.onReturnPressed: (event) => { zoom.commitText(); focus = false }
            Keys.onEnterPressed: (event) => { zoom.commitText(); focus = false }
            readOnly: zoom.readonly || (zoom.recurring && zoom.scope === "")
            onActiveFocusChanged: if (!activeFocus) zoom.commitText()
        }
        // local do evento, logo depois do texto, na linha seguinte da pauta
        Text {
            textFormat: Text.PlainText
            objectName: "zoomLocation"
            visible: zoom.readonly && zoom.location !== ""
            x: textEdit.x
            width: textEdit.width
            anchors.baseline: textEdit.baseline
            anchors.baselineOffset: textEdit.lineCount * note.pitch
            text: "Local: " + zoom.location
            wrapMode: Text.Wrap
            maximumLineCount: 3
            elide: Text.ElideRight
            lineHeightMode: Text.FixedHeight
            lineHeight: note.pitch
            font: textEdit.font
            color: theme.palette.inkMuted
        }
        MouseArea {                         // tarefa que repete: pergunta antes de editar
            objectName: "zoomTextGuard"
            x: textEdit.x; y: note.listY
            width: textEdit.width; height: note.lineCount * note.pitch
            enabled: zoom.recurring && zoom.scope === ""
            visible: enabled
            cursorShape: Qt.IBeamCursor
            onPressed: scopeAsk.ask(textEdit, function(sc) {
                zoom.scope = sc
                textEdit.forceActiveFocus()
                textEdit.cursorPosition = textEdit.length
            })
        }
    }
}
