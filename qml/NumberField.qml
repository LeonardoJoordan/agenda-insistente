import QtQuick
import PaperKit

// Número ajustável sem digitação, para o post-it "Repetir": ‹ 15 ›. As setas
// andam de 1 em 1 (segurar o clique não repete); a roda do mouse também, e para
// baixo = mais, como nos horários. O valor fica entre minValue e maxValue.
// O número tem largura fixa (a do maior texto possível): clicando sem parar, a seta ›
// não anda (1.1.0, pedido do usuário: "95 %" → "100 %" empurrava a seta).
Item {
    id: nf
    property int value: 1
    property int minValue: 1
    property int maxValue: 99
    property int digits: 1               // zeros à esquerda (2: "05")
    property int stepSize: 1             // cada clique anda isso; com mais de 1, cai nos múltiplos
    property string suffix: ""           // ex.: " %"
    property int fontSize: theme.repeat.numberSize
    property string seedKey: "number"
    signal edited(int value)

    implicitWidth: row.implicitWidth
    implicitHeight: label.implicitHeight
    opacity: enabled ? 1 : 0.45

    // o mais largo dos textos possíveis: os extremos e os algarismos largos no maior tamanho
    readonly property real labelWidth: {
        var n = Math.max(("" + maxValue).length, ("" + minValue).length, digits)
        var w = 0
        var samples = [text(minValue), text(maxValue)]
        for (var d = 0; d <= 9; d++) samples.push(("" + d).repeat(n) + suffix)
        for (var i = 0; i < samples.length; i++) w = Math.max(w, metrics.advanceWidth(samples[i]))
        return Math.ceil(w) + 2
    }
    FontMetrics { id: metrics; font: label.font }

    function text(v) { var s = "" + v; while (s.length < digits) s = "0" + s; return s + suffix }
    function step(d) {
        if (!enabled) return
        var v = value + d * stepSize
        if (stepSize > 1)                // 87 → 90 ou 85, e não 92/82
            v = d > 0 ? Math.floor(value / stepSize) * stepSize + stepSize
                      : Math.ceil(value / stepSize) * stepSize - stepSize
        v = Math.max(minValue, Math.min(maxValue, v))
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
            width: nf.labelWidth
            horizontalAlignment: Text.AlignHCenter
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
