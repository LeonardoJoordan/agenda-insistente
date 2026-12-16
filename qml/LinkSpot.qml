import QtQuick

// O link sob o mouse, para a MouseArea que já cuida do texto (linha, bloco, só leitura):
// mostra o site na dica e abre no clique. O cursor é da MouseArea (hot → dedo).
QtObject {
    id: spot
    required property var area             // a MouseArea, com hoverEnabled
    required property var label            // o LinkedText
    readonly property var link: label.visible && area.containsMouse
                                ? label.linkAt(area.mouseX + area.x - label.x) : null
    readonly property bool hot: link !== null
    property var tipOn: null
    readonly property string url: link ? link.url : ""
    onUrlChanged: {
        if (tipOn) hoverTip.hide(tipOn)
        tipOn = link ? link.item : null
        if (link) hoverTip.show(link.item, "Abrir no navegador: " + link.host)
    }
    // true = havia um link ali, e ele foi aberto
    function open(mouse) {
        var l = label.visible ? label.linkAt(mouse.x + area.x - label.x) : null
        return !!l && agenda.openLink(l.url)
    }
}
