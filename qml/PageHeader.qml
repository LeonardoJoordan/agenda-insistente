import QtQuick
import PaperKit

// A marca e o divisor permanecem no mesmo lugar ao virar a folha.
Item {
    id: header
    property alias dividerSeed: divider.seedKey
    readonly property var style: theme.layout.dailyHeader
    anchors.horizontalCenter: parent.horizontalCenter
    y: style.top
    width: style.width
    height: style.height

    Item {
        id: brand
        width: header.style.brandWidth
        height: parent.height
        Text {
            textFormat: Text.PlainText
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.baseline: parent.top
            anchors.baselineOffset: header.style.titleBaseline
            text: "AGENDA"
            font.family: theme.fonts.title
            font.pixelSize: header.style.titleSize
            font.letterSpacing: theme.layout.titleSpacing
            color: theme.palette.title
        }
        Text {
            textFormat: Text.PlainText
            id: signature
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.baseline: parent.top
            anchors.baselineOffset: header.style.signatureBaseline
            text: "Insistente"
            font.family: theme.fonts.display
            font.bold: true
            font.pixelSize: header.style.signatureSize
            color: theme.palette.title
        }
        InkStrike {
            anchors.right: signature.left
            anchors.rightMargin: header.style.flourishGap
            y: header.style.flourishY
            width: header.style.flourishWidth; height: header.style.flourishHeight
            seedKey: "brand.left"
            tone: "title"
        }
        InkStrike {
            anchors.left: signature.right
            anchors.leftMargin: header.style.flourishGap
            y: header.style.flourishY
            width: header.style.flourishWidth; height: header.style.flourishHeight
            seedKey: "brand.right"
            tone: "title"
        }
    }

    InkStrike {
        id: divider
        anchors.verticalCenter: parent.verticalCenter
        x: header.style.dividerX - width / 2
        width: header.height
        height: header.style.flourishHeight
        rotation: 90
        tone: "inkFaint"
        seedKey: "agenda.divider"
    }
}
