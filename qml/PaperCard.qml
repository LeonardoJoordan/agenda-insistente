import QtQuick
import PaperKit

// A área de conteúdo não inclui a sombra. Reservar a mesma folga na
// textura e na máscara da janela para que a penumbra termine transparente.
Item {
    id: card
    required property string seedKey
    property var shadow: theme.cardShadow
    readonly property real shadowMargin: Math.ceil(shadow.spread
        + Math.max(Math.abs(shadow.dx), Math.abs(shadow.dy))) + 1
    readonly property var maskMargins: ({ l: shadowMargin, t: shadowMargin,
                                         r: shadowMargin, b: shadowMargin })

    PaperSheet {
        anchors.fill: parent
        anchors.margins: -bleed
        bleed: card.shadowMargin
        shadow: card.shadow
        seedKey: card.seedKey
    }
}
