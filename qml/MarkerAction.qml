import QtQuick
import PaperKit

// Ações de texto: o mouse mostra o marca-texto. Em perguntas com navegação
// pelo teclado, o diálogo controla "marked" para destacar uma única resposta.
Text {
    textFormat: Text.PlainText
    id: action
    required property string seedKey
    property bool danger: false
    property string markerColor: danger ? theme.erase.dangerMarker : prefs.markerColor
    property bool padded: false
    readonly property bool hovered: area.containsMouse || area.pressed
    property bool marked: hovered
    property alias areaName: area.objectName
    signal entered()
    signal clicked()

    font.family: theme.fonts.body
    font.pixelSize: padded ? theme.layout.settingsTextSize : theme.layout.actionSize
    leftPadding: padded ? theme.layout.actionPadX : 0
    rightPadding: leftPadding
    topPadding: padded ? theme.layout.actionHitMargin : 0
    bottomPadding: topPadding
    color: theme.palette.ink
    InkMarker {
        z: -1
        visible: action.enabled && action.marked
        x: action.leftPadding - theme.layout.actionPad
        width: action.contentWidth + 2 * theme.layout.actionPad
        height: Math.round(action.font.pixelSize * theme.layout.actionStroke)
        y: action.baselineOffset - height + theme.layout.actionOffset
        customColor: action.markerColor
        seedKey: action.seedKey
    }
    MouseArea {
        id: area
        anchors.fill: parent
        anchors.margins: -Math.max(0, theme.layout.actionHitMargin - action.topPadding)
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onEntered: action.entered()
        onClicked: action.clicked()
    }
}
