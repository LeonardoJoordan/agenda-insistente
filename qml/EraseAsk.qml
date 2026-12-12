import QtQuick
import PaperKit

// "Apagar esta tarefa?" (2026-12-12, pedido do usuário): a borracha da linha ou do
// bloco abre um pedacinho de papel junto dela, com o resto esmaecido, como o ajuste de
// horário. O "não" vem marcado: Enter sozinho não apaga. Numa tarefa que repete, as
// opções já dizem o alcance (só este dia / este e os próximos), sem outra pergunta.
// Clique numa resposta, ou ←/→ e Enter; Esc ou clicar fora desiste.
//
// Uso (de qualquer componente da janela): eraseAsk.ask(borracha, id, título, repete)
Item {
    id: ea
    property bool shown: false
    property int choice: 0
    property string itemId: ""
    property string itemTitle: ""
    property bool recurring: false
    property real anchorRight: 0
    property real anchorTop: 0
    property real anchorBottom: 0
    readonly property alias card: card
    // [rótulo, escopo]; escopo "" = não apagar
    readonly property var options: recurring
        ? [["só este dia", "day"], ["este e os próximos", "following"], ["não", ""]]
        : [["sim, apagar", "day"], ["não", ""]]
    visible: shown

    function ask(anchor, id, title, rec) {
        if (!id) return
        var p = anchor.mapToItem(ea, 0, 0)
        anchorRight = p.x + anchor.width
        anchorTop = p.y
        anchorBottom = p.y + anchor.height
        itemId = id
        itemTitle = title
        recurring = !!rec
        choice = options.length - 1          // "não"
        shown = true
        card.forceActiveFocus()
    }
    function answer(i) {
        var scope = options[i][1], id = itemId
        close()
        // apagar recria os delegados das tarefas: fora do clique
        if (scope) Qt.callLater(function() { agenda.deleteItem(id, scope) })
    }
    function close() {
        if (!shown) return
        shown = false
        card.focus = false
    }

    MouseArea { anchors.fill: parent; onPressed: ea.close() }   // clicar fora desiste

    PaperCard {
        id: card
        objectName: "eraseCard"
        seedKey: "erase.card"
        readonly property real padX: theme.erase.padX
        width: Math.max(question.implicitWidth, titleText.width, choices.implicitWidth) + 2 * padX
        height: theme.erase.height
        // embaixo da borracha, com a borda direita junto dela; sem espaço, em cima
        x: Math.max(shadowMargin, Math.min(ea.width - width - shadowMargin, ea.anchorRight + padX / 2 - width))
        y: ea.anchorBottom + 6 + height <= ea.height - shadowMargin ? ea.anchorBottom + 6
                                                         : Math.max(shadowMargin, ea.anchorTop - height - 6)

        Keys.onShortcutOverride: (event) => { if (ea.shown && event.key === Qt.Key_Escape) event.accepted = true }
        Keys.onEscapePressed: ea.close()
        Keys.onLeftPressed: ea.choice = Math.max(0, ea.choice - 1)
        Keys.onRightPressed: ea.choice = Math.min(ea.options.length - 1, ea.choice + 1)
        Keys.onTabPressed: ea.choice = (ea.choice + 1) % ea.options.length
        Keys.onReturnPressed: ea.answer(ea.choice)
        Keys.onEnterPressed: ea.answer(ea.choice)

        MouseArea { anchors.fill: parent }       // o papel não desiste

        Text {
            textFormat: Text.PlainText
            id: question
            x: card.padX
            y: theme.erase.questionY
            text: ea.recurring ? "Apagar esta tarefa que se repete?" : "Apagar esta tarefa?"
            font.family: theme.fonts.body
            font.pixelSize: theme.erase.questionSize
            color: theme.palette.inkMuted
        }
        Text {
            textFormat: Text.PlainText
            id: titleText
            x: card.padX
            y: theme.erase.titleY
            width: Math.min(implicitWidth, theme.erase.titleMaxW)
            elide: Text.ElideRight
            text: "“" + ea.itemTitle + "”"
            font.family: theme.fonts.body
            font.pixelSize: theme.erase.titleSize
            color: theme.palette.ink
        }
        Row {
            id: choices
            x: card.padX
            y: theme.erase.choicesY
            spacing: theme.erase.gap
            Repeater {
                model: ea.options
                delegate: MarkerAction {
                    id: opt
                    required property var modelData
                    required property int index
                    readonly property bool erases: modelData[1] !== ""
                    objectName: "erase." + (modelData[1] || "no")
                    text: modelData[0]
                    font.pixelSize: theme.erase.choiceSize
                    seedKey: "erase.mark." + index
                    marked: ea.choice === index
                    danger: erases
                    onEntered: ea.choice = index
                    onClicked: ea.answer(index)
                }
            }
        }
    }
}
