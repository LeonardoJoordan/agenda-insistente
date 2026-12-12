import QtQuick
import PaperKit

// A pergunta antes de editar uma tarefa que repete (pedido do usuário): vale só
// para este dia ou para este e os próximos? Um pedacinho de papel logo abaixo do
// que foi clicado (o texto, o horário, a ✱, o bloco arrastado).
// Clique numa resposta, ou ←/→ e Enter (1 e 2 também); Esc ou clicar fora desiste.
//
// Uso (de qualquer componente da janela): scopeAsk.ask(itemClicado,
//     function(scope) { … "day" ou "following" … }, function() { … desistiu … })
Item {
    id: sa
    property bool shown: false
    property int choice: 0                 // 0 = só este dia, 1 = este e os próximos
    property var onChoose: null
    property var onCancel: null
    property real anchorX: 0
    property real anchorTop: 0
    property real anchorBottom: 0
    readonly property alias card: card
    readonly property var scopes: ["day", "following"]
    visible: shown

    function ask(anchor, choose, cancel) {
        if (shown) finish(null)
        var p = anchor.mapToItem(sa, 0, 0)
        anchorX = p.x
        anchorTop = p.y
        anchorBottom = p.y + anchor.height
        onChoose = choose
        onCancel = cancel || null
        choice = 0
        shown = true
        card.forceActiveFocus()
    }
    function finish(scope) {
        var ok = onChoose, no = onCancel
        onChoose = null; onCancel = null
        shown = false
        card.focus = false
        if (scope && ok) ok(scope)
        else if (!scope && no) no()
    }
    function answer(i) { finish(scopes[i]) }
    function cancel() { if (shown) finish(null) }

    MouseArea { anchors.fill: parent; onPressed: sa.cancel() }   // clicar fora desiste

    PaperCard {
        id: card
        objectName: "scopeCard"
        seedKey: "scope.card"
        readonly property real padX: theme.scope.padX
        width: Math.max(question.implicitWidth, choices.implicitWidth) + 2 * padX
        height: theme.scope.height
        // embaixo do que foi clicado; sem espaço, em cima
        x: Math.max(shadowMargin, Math.min(sa.width - width - shadowMargin, sa.anchorX - padX))
        y: sa.anchorBottom + 6 + height <= sa.height - shadowMargin ? sa.anchorBottom + 6
                                                         : Math.max(shadowMargin, sa.anchorTop - height - 6)
        // sem focus: true: escondido, ele ficaria com o foco da janela e engoliria o Esc
        // dos post-its (ask() põe o foco aqui só quando abre)

        // Esc aqui, não nos atalhos dos post-its que estiverem abertos por baixo
        Keys.onShortcutOverride: (event) => { if (sa.shown && event.key === Qt.Key_Escape) event.accepted = true }
        Keys.onEscapePressed: sa.cancel()
        Keys.onLeftPressed: sa.choice = 0
        Keys.onRightPressed: sa.choice = 1
        Keys.onTabPressed: sa.choice = 1 - sa.choice
        Keys.onReturnPressed: sa.answer(sa.choice)
        Keys.onEnterPressed: sa.answer(sa.choice)
        Keys.onPressed: (event) => {
            if (event.key === Qt.Key_1) { sa.answer(0); event.accepted = true }
            else if (event.key === Qt.Key_2) { sa.answer(1); event.accepted = true }
        }

        MouseArea { anchors.fill: parent }       // o papel não desiste

        Text {
            textFormat: Text.PlainText
            id: question
            x: card.padX
            y: theme.scope.questionY
            text: "Esta tarefa se repete. Alterar:"
            font.family: theme.fonts.body
            font.pixelSize: theme.scope.questionSize
            color: theme.palette.inkMuted
        }
        Row {
            id: choices
            x: card.padX
            y: theme.scope.choicesY
            spacing: theme.scope.gap
            Repeater {
                model: ["só este dia", "este e os próximos"]
                delegate: MarkerAction {
                    id: opt
                    required property string modelData
                    required property int index
                    objectName: "scope." + sa.scopes[index]
                    text: modelData
                    font.pixelSize: theme.scope.choiceSize
                    seedKey: "scope.mark." + index
                    marked: sa.choice === index
                    onEntered: sa.choice = index
                    onClicked: sa.answer(index)
                }
            }
        }
    }
}
