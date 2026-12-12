import QtQuick

// Mostra o texto explicativo (hoverTip) com o mouse parado no item onde fica.
//     InkStar { … TipHover { tip: "Destacar esta tarefa" } }
// O texto pode mudar com o mouse em cima (ex.: depois de clicar na ✱).
HoverHandler {
    id: th
    property string tip: ""
    cursorShape: Qt.PointingHandCursor
    onHoveredChanged: hovered ? hoverTip.show(target, tip) : hoverTip.hide(target)
    onTipChanged: if (hovered) hoverTip.show(target, tip)
}
