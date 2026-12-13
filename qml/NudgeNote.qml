import QtQuick
import PaperKit

// Cutucada (1.1.0, pedido do usuário): depois de horas sem uso, a agenda aparece
// "do nada" com um post-it amarelo e uma frase curta, divertida ou sarcástica
// (data/cutucadas.json; quando, em agenda/reminders.py). "anotar agora" vai para
// hoje e põe o cursor na linha da hora atual; "agora não", Esc ou clicar fora fecha.
// Não fecha sozinho quando a janela perde o foco: ela pode ter aparecido sem foco.
//
// Uso: nudge.open(frase); writeRequested() pede a linha da hora atual (Main.qml).
Item {
    id: nn
    property bool shown: false
    property string message: ""
    property int choice: 0
    readonly property alias note: note
    readonly property var options: ["anotar agora", "agora não"]
    signal writeRequested()
    visible: shown

    function open(text) {
        shown = false                  // já aberta: a máscara acompanha o lugar novo
        message = text
        choice = 0
        jit.shuffle()
        shown = true
        note.forceActiveFocus()
    }
    function close() {
        if (!shown) return
        shown = false
        note.focus = false
    }
    function answer(i) {
        close()
        if (i === 0) writeRequested()
    }

    PostItJitter { id: jit }       // nunca cai no mesmo lugar
    MouseArea { anchors.fill: parent; onPressed: nn.close() }      // clicar fora fecha

    Item {
        id: note
        objectName: "nudgeNote"
        readonly property var maskMargins: ({ l: 14, t: 14, r: 14, b: 14 })
        width: theme.nudge.noteW
        height: theme.nudge.noteH
        anchors.centerIn: parent
        anchors.horizontalCenterOffset: jit.dx
        anchors.verticalCenterOffset: jit.dy

        Keys.onShortcutOverride: (event) => { if (nn.shown && event.key === Qt.Key_Escape) event.accepted = true }
        Keys.onEscapePressed: nn.close()
        Keys.onLeftPressed: nn.choice = 0
        Keys.onRightPressed: nn.choice = 1
        Keys.onTabPressed: nn.choice = 1 - nn.choice
        Keys.onReturnPressed: nn.answer(nn.choice)
        Keys.onEnterPressed: nn.answer(nn.choice)

        MouseArea { anchors.fill: parent }       // o post-it não fecha

        StickyNote {
            anchors.fill: parent
            angle: theme.nudge.angle + jit.da
            color: theme.nudge.color
            seedKey: "nudge.note"
        }
        Item {
            anchors.fill: parent
            rotation: theme.nudge.angle + jit.da
            Text {
                textFormat: Text.PlainText
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.baseline: parent.top
                anchors.baselineOffset: theme.nudge.titleY
                text: "Psiu!"
                font.family: theme.fonts.display
                font.bold: true
                font.pixelSize: theme.nudge.titleSize
                color: theme.palette.accent
            }
            Text {
                textFormat: Text.PlainText
                objectName: "nudgeText"
                x: theme.nudge.padX
                y: theme.nudge.textY - font.pixelSize
                width: parent.width - 2 * theme.nudge.padX
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.WordWrap
                maximumLineCount: 3
                elide: Text.ElideRight
                text: nn.message
                font.family: theme.fonts.body
                font.pixelSize: theme.nudge.textSize
                color: theme.palette.ink
            }
            Text {
                textFormat: Text.PlainText
                anchors.right: parent.right
                anchors.rightMargin: theme.nudge.padX
                anchors.bottom: choices.top
                anchors.bottomMargin: 4
                text: "— sua agenda"
                font.family: theme.fonts.display
                font.pixelSize: theme.nudge.signSize
                color: theme.palette.inkMuted
            }
            Row {
                id: choices
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.bottom: parent.bottom
                anchors.bottomMargin: theme.nudge.choicesBottom
                spacing: theme.nudge.gap
                Repeater {
                    model: nn.options
                    delegate: MarkerAction {
                        required property string modelData
                        required property int index
                        objectName: "nudge." + index
                        text: modelData
                        font.pixelSize: theme.nudge.choiceSize
                        seedKey: "nudge.mark." + index
                        marked: nn.choice === index
                        onEntered: nn.choice = index
                        onClicked: nn.answer(index)
                    }
                }
            }
        }
    }
}
