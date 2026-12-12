import QtQuick
import PaperKit

// Texto explicativo ao parar o mouse num ícone (2026-12-12, pedido do usuário): uma
// tirinha de papel logo acima do ícone (sem espaço, embaixo), depois de uma pausa
// curta. Um só para a janela inteira: os ícones chamam hoverTip.show(item, texto) e
// hoverTip.hide(item), em geral pelo TipHover. Qualquer clique esconde.
Item {
    id: ht
    property Item target: null
    property string text: ""
    property bool shown: false
    readonly property alias card: card
    readonly property bool active: shown && target !== null && target.visible && text !== ""
    visible: active
    signal placed()                   // a tirinha mudou de lugar: a máscara da janela acompanha

    function show(item, txt) {
        if (!txt) { hide(item); return }
        if (target === item && text === txt && shown) return
        target = item
        text = txt
        if (shown) place()            // trocou de ícone com a tirinha aberta: troca na hora
        else delay.restart()
    }
    function hide(item) {
        if (item && item !== target) return
        delay.stop()
        shown = false
        target = null
    }
    function place() {
        if (!target) return
        var p = target.mapToItem(ht, 0, 0)
        var w = card.width, h = card.height, g = theme.tip.gap
        var margin = card.shadowMargin
        card.x = Math.max(margin, Math.min(ht.width - w - margin, p.x + target.width / 2 - w / 2))
        card.y = p.y - h - g >= margin ? p.y - h - g : p.y + target.height + g
        if (shown) placed()
    }
    onActiveChanged: if (active) place()

    Timer {
        id: delay
        interval: theme.tip.delayMs
        onTriggered: if (ht.target) { ht.place(); ht.shown = true }
    }

    PaperCard {
        id: card
        objectName: "hoverTipCard"
        seedKey: "hover.tip"
        shadow: theme.tip.shadow
        width: Math.min(label.implicitWidth, theme.tip.maxW) + 2 * theme.tip.padX
        height: label.height + 2 * theme.tip.padY
        onWidthChanged: ht.place()
        onHeightChanged: ht.place()
        Text {
            textFormat: Text.PlainText
            id: label
            x: theme.tip.padX; y: theme.tip.padY
            width: Math.min(implicitWidth, theme.tip.maxW)
            wrapMode: Text.WordWrap
            text: ht.text
            font.family: theme.fonts.body
            font.pixelSize: theme.tip.size
            color: theme.palette.ink
        }
    }
}
