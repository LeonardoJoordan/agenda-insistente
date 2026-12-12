import QtQuick
import PaperKit

// Eventos de dia inteiro (e de vários dias) como post-its colados no cabeçalho da
// folha, de cada lado da frase do dia, logo abaixo das setas, passando um pouco por
// cima da primeira linha (pedido do usuário, 2026-12-12; substituiu a faixa de 1/4).
// Até 4 (metade de cada lado). O primeiro vai para a DIREITA e o lado direito pega o
// ímpar (2026-12-12, pedido do usuário: um evento só fica à direita; o 2º vai para a
// esquerda, quase espelhado). Mais que isso: o 4º vira "+N" (à esquerda), que abre a
// lista do dia logo abaixo dele. Clicar num post-it abre o post-it da lupa (leitura).
// Feriado: verde-água, a cor do rabisco do calendário; os outros, a cor da agenda.
Item {
    id: st
    property real leftX: 0          // zona da esquerda: [leftX, leftX + leftW]
    property real leftW: 0
    property real rightX: 0         // zona da direita
    property real rightW: 0
    property real bottomY: 0        // base dos post-its (já com a sobreposição na 1ª linha)
    property real veil: 0
    property string day: ""
    signal open(string itemId)

    readonly property var items: agenda.allDay
    readonly property int maxShown: 4
    readonly property bool overflow: items.length > maxShown
    // o que vira post-it: até 4; com mais, 3 + o "+N"
    readonly property var shown: overflow ? items.slice(0, maxShown - 1).concat([{ more: true }])
                                          : items
    readonly property int nRight: Math.ceil(shown.length / 2)
    readonly property int nLeft: shown.length - nRight
    // o "+N" é o último: cai à esquerda quando há 4 (2 + 2)
    readonly property bool moreOnLeft: overflow && shown.length - 1 >= nRight
    readonly property real h: theme.sticker.height
    readonly property real gap: theme.sticker.gap
    property bool listOpen: false

    function colorOf(it) {
        if (it.more) return theme.palette.inkFaint
        if (it.holiday === 1) return theme.calendar.weekendColor
        return it.color || theme.sticker.fallback
    }
    function geom(i) {
        var left = i >= nRight
        var k = left ? nLeft : nRight
        var j = left ? i - nRight : i
        var zx = left ? leftX : rightX, zw = left ? leftW : rightW
        // largura de post-it (mais quadrado que etiqueta); o grupo fica no meio da zona,
        // que é embaixo da seta daquele lado
        var w = Math.min(theme.sticker.maxWidth, (zw - (k - 1) * gap) / k)
        var x0 = zx + (zw - (k * w + (k - 1) * gap)) / 2
        return { x: x0 + j * (w + gap), w: w }
    }
    // Cada post-it colado à mão (2026-12-12, pedido do usuário): sempre pendendo para a
    // direita (lado direito mais baixo), mas com ângulo e lugar um pouco diferentes por
    // evento e por dia, como a pauta: o mesmo padrão sem se repetir. Determinístico
    // (o mesmo evento no mesmo dia não pula ao redesenhar).
    function rand01(key) {                   // FNV-1a de 32 bits → [0, 1)
        var h = 0x811c9dc5
        for (var i = 0; i < key.length; i++) {
            h ^= key.charCodeAt(i)
            h = Math.imul(h, 0x01000193)
        }
        return (h >>> 0) / 4294967296
    }
    function jitter(key, part) { return st.rand01(key + "." + part) * 2 - 1 }   // [-1, 1)

    onDayChanged: listOpen = false

    Repeater {
        model: st.shown
        delegate: Item {
            id: note
            required property var modelData
            required property int index
            readonly property var g: st.geom(index)
            readonly property string key: "sticker." + st.day + "." + (modelData.itemId || "more")
            readonly property real angle: theme.sticker.tiltMin
                + (theme.sticker.tiltMax - theme.sticker.tiltMin) * st.rand01(key + ".a")
            objectName: modelData.more ? "allDayMore" : "allDay." + index
            x: g.x + theme.sticker.jitterX * st.jitter(key, "x"); width: g.w
            y: st.bottomY - st.h + theme.sticker.jitterY * st.jitter(key, "y"); height: st.h

            StickyNote {
                anchors.fill: parent
                angle: note.angle
                color: st.colorOf(note.modelData)
                veil: st.veil
                seedKey: note.key
            }
            Item {
                anchors.fill: parent
                rotation: note.angle
                opacity: 1 - st.veil
                Text {
                    textFormat: Text.PlainText
                    id: title
                    x: theme.sticker.padX
                    y: st.h * theme.sticker.glueFraction * 0.75
                    width: parent.width - 2 * theme.sticker.padX
                    text: note.modelData.more ? "+" + (st.items.length - st.maxShown + 1) + " eventos"
                                              : note.modelData.title
                    wrapMode: Text.Wrap
                    maximumLineCount: noteText.visible ? 2 : 3
                    elide: Text.ElideRight
                    lineHeightMode: Text.FixedHeight
                    lineHeight: Math.round(theme.sticker.titleSize * 1.08)
                    horizontalAlignment: note.modelData.more ? Text.AlignHCenter : Text.AlignLeft
                    font.family: theme.fonts.body
                    font.pixelSize: theme.sticker.titleSize
                    color: theme.palette.ink
                }
                Text {
                    textFormat: Text.PlainText
                    id: noteText
                    visible: !note.modelData.more && note.modelData.note !== ""
                    x: title.x
                    y: title.y + title.height
                    width: title.width
                    text: note.modelData.note || ""
                    elide: Text.ElideRight
                    font.family: theme.fonts.body
                    font.pixelSize: theme.sticker.noteSize
                    color: theme.palette.inkMuted
                }
            }
            MouseArea {
                anchors.fill: parent
                cursorShape: Qt.PointingHandCursor
                onClicked: {
                    if (note.modelData.more) st.listOpen = !st.listOpen
                    else st.open(note.modelData.itemId)
                }
            }
        }
    }

    // "+N": a lista do dia, num post-it maior que desce por cima da folha. Clicar fora fecha.
    MouseArea {
        visible: st.listOpen
        x: -st.parent.x; y: -st.parent.y
        width: st.parent ? st.parent.width : 0; height: st.parent ? st.parent.height : 0
        onPressed: st.listOpen = false
    }
    Item {
        id: list
        objectName: "allDayList"
        visible: st.listOpen
        readonly property real rowH: theme.sticker.listRowH
        width: theme.sticker.listW
        height: st.items.length * rowH + 2 * theme.sticker.padX + 8
        x: st.moreOnLeft ? st.leftX : st.rightX + st.rightW - width
        y: st.bottomY - 4
        StickyNote {
            anchors.fill: parent
            color: theme.palette.paperShade
            seedKey: "sticker.list." + st.day
        }
        Column {
            x: theme.sticker.padX + 2
            y: theme.sticker.padX + 6
            width: list.width - 2 * x
            Repeater {
                model: st.items
                delegate: Item {
                    id: row
                    required property var modelData
                    width: parent.width; height: list.rowH
                    InkGlyph {
                        id: dot
                        glyph: "dot"
                        width: theme.google.dotSize; height: theme.google.dotSize
                        anchors.verticalCenter: parent.verticalCenter
                        customColor: st.colorOf(row.modelData)
                        seedKey: "sticker.list.dot." + row.modelData.itemId
                    }
                    Text {
                        textFormat: Text.PlainText
                        anchors.left: dot.right; anchors.leftMargin: 6
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        text: row.modelData.title + (row.modelData.note ? "  · " + row.modelData.note : "")
                        elide: Text.ElideRight
                        font.family: theme.fonts.body
                        font.pixelSize: theme.sticker.titleSize
                        color: theme.palette.ink
                    }
                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: { st.listOpen = false; st.open(row.modelData.itemId) }
                    }
                }
            }
        }
    }
}
