import QtQuick
import PaperKit

// Horário ajustável (HH:MM), sem digitação. Clicar na hora ou nos minutos ativa
// o campo e escolhe a parte; o marca-texto mostra qual parte está em ajuste, e
// setinhas desenhadas aparecem em cima e embaixo. Ajusta com as setas, com a
// roda do mouse sobre a parte ou com ↑/↓ (←/→ trocam de parte). Para baixo =
// mais tarde, como na página (pedido do usuário): ▼, ↓ e a roda para baixo avançam. A hora anda de
// 1 em 1; os minutos, de agenda.snapMinutes em snapMinutes. O valor fica sempre
// entre minValue e maxValue (minutos desde as 00:00).
FocusScope {
    id: field
    property int value: 0
    property int minValue: 0
    property int maxValue: 1440
    property bool active: false
    property int part: 0                  // 0 = hora, 1 = minutos
    property int fontSize: 32
    property string seedKey: "time"

    signal activateRequested()            // clicou: o dono decide quem fica ativo
    signal edited(int value)

    implicitWidth: row.implicitWidth
    implicitHeight: row.implicitHeight

    // minutos desde as 00:00; 1440 (fim à meia-noite) aparece como 00:00
    function hh() { var t = value % 1440; return Math.floor(t / 60) }
    function mm() { var t = value % 1440; return t % 60 }
    function two(n) { return (n < 10 ? "0" : "") + n }
    function step(p, dir) {
        var v = value + dir * (p === 0 ? 60 : agenda.snapMinutes)
        v = Math.max(minValue, Math.min(maxValue, v))
        if (v !== value) edited(v)
    }
    function pick(p) { part = p; activateRequested(); forceActiveFocus() }

    Keys.onUpPressed: step(part, -1)
    Keys.onDownPressed: step(part, 1)
    Keys.onLeftPressed: part = 0
    Keys.onRightPressed: part = 1

    component Part: Item {
        id: pt
        property int which: 0
        property string label: ""
        width: txt.implicitWidth
        height: txt.implicitHeight
        readonly property bool current: field.active && field.part === which

        InkMarker {
            visible: pt.current
            x: -4; width: parent.width + 8
            height: Math.round(field.fontSize * 0.62)
            y: txt.baselineOffset - height + Math.round(field.fontSize * 0.14)
            customColor: prefs.markerColor
            seedKey: field.seedKey + ".mark." + pt.which
        }
        Text {
            textFormat: Text.PlainText
            id: txt
            text: pt.label
            font.family: theme.fonts.display
            font.pixelSize: field.fontSize
            font.bold: true
            color: theme.palette.ink
        }
        // ▲ e ▼: a seta ‹ › da página, girada
        InkArrow {
            objectName: "up" + pt.which
            visible: field.active
            direction: 1; rotation: -90
            width: 24; height: 26
            anchors.horizontalCenter: parent.horizontalCenter
            y: -height + 9
            tone: pt.current ? "ink" : "inkMuted"
            seedKey: field.seedKey + ".up." + pt.which
            TapHandler { onTapped: { field.pick(pt.which); field.step(pt.which, -1) } }
            HoverHandler { cursorShape: Qt.PointingHandCursor }
        }
        InkArrow {
            objectName: "down" + pt.which
            visible: field.active
            direction: 1; rotation: 90
            width: 24; height: 26
            anchors.horizontalCenter: parent.horizontalCenter
            y: txt.height - 11
            tone: pt.current ? "ink" : "inkMuted"
            seedKey: field.seedKey + ".down." + pt.which
            TapHandler { onTapped: { field.pick(pt.which); field.step(pt.which, 1) } }
            HoverHandler { cursorShape: Qt.PointingHandCursor }
        }
        MouseArea {
            objectName: "part" + pt.which
            anchors.fill: txt
            cursorShape: Qt.PointingHandCursor
            onClicked: field.pick(pt.which)
            onWheel: (wheel) => {
                field.pick(pt.which)
                if (wheel.angleDelta.y !== 0) field.step(pt.which, wheel.angleDelta.y < 0 ? 1 : -1)
            }
        }
    }

    Row {
        id: row
        Part { which: 0; label: field.two(field.hh()) }
        Text {
            textFormat: Text.PlainText
            text: ":"
            font.family: theme.fonts.display
            font.pixelSize: field.fontSize
            font.bold: true
            color: theme.palette.ink
        }
        Part { which: 1; label: field.two(field.mm()) }
    }
}
