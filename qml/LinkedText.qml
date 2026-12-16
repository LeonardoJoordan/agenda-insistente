import QtQuick

// Uma linha de texto com os links sublinhados, por cima de um TextInput fora da edição (que
// fica transparente e continua dono do texto). Cada pedaço é um Text comum, sem HTML.
Item {
    id: lt
    property string text: ""
    property var links: []                 // agenda.links(text)
    property font font
    property color color
    readonly property real fullW: fm.advanceWidth(text)
    readonly property real textW: Math.min(fullW, width)      // o que aparece
    baselineOffset: fm.ascent
    height: fm.height

    FontMetrics { id: fm; font: lt.font }

    // o link em x (coordenadas daqui): {url, host, item}, ou null
    function linkAt(x) {
        for (var i = 0; i < rep.count; i++) {
            var s = rep.itemAt(i)
            if (s && s.link && s.visible && x >= s.x && x <= s.x + s.contentWidth)
                return { url: s.link.url, host: s.link.host, item: s }
        }
        return null
    }

    Repeater {
        id: rep
        model: {
            var out = [], at = 0
            for (var i = 0; i < lt.links.length; i++) {
                var l = lt.links[i]
                if (l.start > at) out.push({ start: at, text: lt.text.slice(at, l.start) })
                out.push({ start: l.start, text: lt.text.slice(l.start, l.end), link: l })
                at = l.end
            }
            if (at < lt.text.length) out.push({ start: at, text: lt.text.slice(at) })
            return out
        }
        delegate: Text {
            required property var modelData
            readonly property var link: modelData.link || null
            textFormat: Text.PlainText
            x: fm.advanceWidth(lt.text.slice(0, modelData.start))
            width: Math.max(1, Math.min(implicitWidth, lt.width - x))
            visible: lt.width - x > lt.font.pixelSize * 0.6
            text: modelData.text
            elide: Text.ElideRight
            font.family: lt.font.family
            font.pixelSize: lt.font.pixelSize
            font.underline: !!link
            color: link ? theme.palette.link : lt.color
        }
    }
}
