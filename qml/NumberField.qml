import QtQuick
import PaperKit

// Número ajustável sem digitação, para o post-it "Repetir": ‹ 15 ›. As setas
// andam de 1 em 1 (segurar o clique não repete); a roda do mouse também, e para
// baixo = mais, como nos horários. O valor fica entre minValue e maxValue.
Item {
    id: nf
    property int value: 1
    property int minValue: 1
    property int maxValue: 99
    property int digits: 1               // zeros à esquerda (2: "05")
    property int fontSize: theme.repeat.numberSize
    property string seedKey: "number"
    signal edited(int value)

    implicitWidth: row.implicitWidth
    implicitHeight: label.implicitHeight
    opacity: enabled ? 1 : 0.45

    function text(v) { var s = "" + v; while (s.length < digits) s = "0" + s; return s }
    function step(d) {
        if (!enabled) return
        var v = Math.max(minValue, Math.min(maxValue, value + d))
        if (v !== value) edited(v)
    }

    Row {
        id: row
        spacing: 1
        InkArrow {
            objectName: "less"
            direction: -1
            width: theme.repeat.arrowW; height: theme.repeat.arrowH
            anchors.verticalCenter: label.verticalCenter
            tone: nf.value > nf.minValue ? "inkMuted" : "inkFaint"
            seedKey: nf.seedKey + ".less"
            TapHandler { enabled: nf.enabled; onTapped: nf.step(-1) }
            HoverHandler { cursorShape: Qt.PointingHandCursor }
        }
        Text {
            textFormat: Text.PlainText
            id: label
            objectName: "value"
            text: nf.text(nf.value)
            font.family: theme.fonts.body
            font.pixelSize: nf.fontSize
            font.bold: true
            color: theme.palette.ink
        }
        InkArrow {
            objectName: "more"
            direction: 1
            width: theme.repeat.arrowW; height: theme.repeat.arrowH
            anchors.verticalCenter: label.verticalCenter
            tone: nf.value < nf.maxValue ? "inkMuted" : "inkFaint"
            seedKey: nf.seedKey + ".more"
            TapHandler { enabled: nf.enabled; onTapped: nf.step(1) }
            HoverHandler { cursorShape: Qt.PointingHandCursor }
        }
    }
    MouseArea {
        anchors.fill: row
        acceptedButtons: Qt.NoButton
        onWheel: (wheel) => { if (wheel.angleDelta.y !== 0) nf.step(wheel.angleDelta.y < 0 ? 1 : -1) }
    }
}
