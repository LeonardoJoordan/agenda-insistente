import QtQuick
import PaperKit

PageHeader {
    id: header
    required property string title
    required property string backLabel
    signal back()

    Item {
        anchors.right: parent.right
        width: header.style.dateWidth
        height: parent.height
        Text {
            textFormat: Text.PlainText
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.baseline: parent.top
            anchors.baselineOffset: header.style.titleBaseline
            text: header.title
            font.family: theme.fonts.title
            font.pixelSize: theme.layout.settingsTitleSize
            color: theme.palette.title
        }
        Row {
            objectName: "settingsBack"
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            InkArrow {
                direction: -1
                width: header.style.arrowW
                height: header.style.arrowH
                tone: hover.hovered ? "title" : "accent"
                seedKey: "settings.back"
            }
            Text {
                textFormat: Text.PlainText
                anchors.verticalCenter: parent.verticalCenter
                text: header.backLabel
                font.family: theme.fonts.display
                font.pixelSize: theme.layout.settingsBackSize
                color: hover.hovered ? theme.palette.title : theme.palette.accent
            }
            TapHandler { onTapped: header.back() }
            HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
        }
    }
}
