import QtQuick
import PaperKit

Text {
    textFormat: Text.PlainText
    id: heading
    font.family: theme.fonts.display
    font.pixelSize: theme.layout.settingsSectionSize
    font.bold: true
    color: theme.palette.title
    topPadding: theme.folder.sectionGap
    RuledLines {
        anchors.left: parent.right
        anchors.leftMargin: theme.folder.sectionLineGap
        anchors.bottom: parent.bottom
        anchors.bottomMargin: parent.font.pixelSize / 2
        width: Math.max(0, heading.parent.width - heading.width - anchors.leftMargin)
        height: theme.folder.ruleHeight
        count: 0
        tone: "ruleMinor"
        seedKey: "pref.section." + parent.text
    }
}
