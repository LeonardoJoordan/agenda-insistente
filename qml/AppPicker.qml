import QtQuick
import PaperKit

// Lista de programas para marcar quais têm prioridade sobre a agenda:
// com um deles aberto, ela não pula na tela. Abertos agora vêm primeiro.
Item {
    id: picker
    signal back()

    readonly property real marginX: 70
    property string query: ""

    function norm(s) { return s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase() }

    // Filtra pela busca e marca o primeiro de cada grupo (para o título do grupo).
    readonly property var rows: {
        var q = norm(picker.query.trim()), out = [], last = ""
        for (const a of appCatalog.apps) {
            if (q && norm(a.name).indexOf(q) < 0) continue
            out.push({ id: a.id, name: a.name, icon: a.icon, group: a.group, head: a.group !== last })
            last = a.group
        }
        return out
    }

    SettingsHeader {
        id: heading
        title: "PROGRAMAS"
        backLabel: "Voltar a Lembretes"
        onBack: picker.back()
    }
    Text {
        textFormat: Text.PlainText
        id: sub
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.top: heading.bottom
        anchors.topMargin: theme.folder.sectionGap
        width: parent.width - 2 * picker.marginX
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap
        text: "Programas com prioridade pausam os lembretes da agenda enquanto estiverem abertos."
        font.family: theme.fonts.body
        font.pixelSize: theme.layout.settingsHintSize
        color: theme.palette.inkMuted
    }

    // Busca
    Item {
        id: searchRow
        x: picker.marginX
        anchors.top: sub.bottom; anchors.topMargin: 18
        width: parent.width - picker.marginX - 50
        height: 30
        TextInput {
            id: search
            x: 4
            width: parent.width - countText.implicitWidth - 20
            anchors.baseline: parent.bottom
            anchors.baselineOffset: -7
            font.family: theme.fonts.body
            font.pixelSize: theme.layout.settingsTextSize
            color: theme.palette.ink
            selectByMouse: true
            clip: true
            onTextChanged: picker.query = text
            Text {
                textFormat: Text.PlainText
                visible: !search.text
                text: "procurar programa…"
                font: search.font
                color: theme.palette.inkFaint
            }
        }
        Text {
            textFormat: Text.PlainText
            id: countText
            anchors.right: parent.right
            anchors.baseline: search.baseline
            text: appCatalog.checkedIds.length === 0 ? "nenhum marcado"
                : appCatalog.checkedIds.length + (appCatalog.checkedIds.length === 1 ? " marcado" : " marcados")
            font.family: theme.fonts.body
            font.pixelSize: theme.layout.settingsHintSize
            color: theme.palette.inkMuted
        }
        RuledLines {
            x: 0; y: parent.height - 4
            width: parent.width; height: 8
            count: 0
            seedKey: "apps.search.line"
        }
    }

    ListView {
        id: list
        x: picker.marginX
        anchors.top: searchRow.bottom; anchors.topMargin: 8
        anchors.bottom: parent.bottom; anchors.bottomMargin: 30
        width: parent.width - picker.marginX - 50
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        model: picker.rows
        delegate: Item {
            id: row
            required property var modelData
            readonly property bool on: appCatalog.checkedIds.indexOf(modelData.id) >= 0
            width: list.width
            height: (modelData.head ? 40 : 0) + 34

            Text {
                textFormat: Text.PlainText
                visible: row.modelData.head
                y: 10
                text: row.modelData.group
                font.family: theme.fonts.display
                font.pixelSize: theme.layout.settingsSectionSize - 3
                font.bold: true
                color: theme.palette.title
            }
            Item {
                y: row.modelData.head ? 40 : 0
                width: parent.width; height: 34
                InkBox {
                    x: 2
                    width: 22; height: 22
                    anchors.verticalCenter: parent.verticalCenter
                    checked: row.on
                    seedKey: "apps.box." + row.modelData.id
                }
                Image {
                    x: 34
                    width: 22; height: 22
                    anchors.verticalCenter: parent.verticalCenter
                    sourceSize: Qt.size(44, 44)
                    opacity: 0.9
                    source: "image://appicon/" + (row.modelData.icon || "application-x-executable")
                }
                Text {
                    textFormat: Text.PlainText
                    x: 66
                    width: parent.width - x
                    anchors.verticalCenter: parent.verticalCenter
                    elide: Text.ElideRight
                    text: row.modelData.name
                    font.family: theme.fonts.body
                    font.pixelSize: theme.layout.settingsTextSize
                    color: row.on ? theme.palette.ink : theme.palette.inkMuted
                }
                RuledLines {
                    x: 0; y: parent.height - 4
                    width: parent.width; height: 8
                    count: 0
                    tone: "ruleMinor"
                    seedKey: "apps.row." + row.modelData.id
                }
                TapHandler { onTapped: appCatalog.setChecked(row.modelData.id, !row.on) }
                HoverHandler { cursorShape: Qt.PointingHandCursor }
            }
        }
    }

    // Indicador de rolagem discreto
    Rectangle {
        visible: list.visibleArea.heightRatio < 1
        x: list.x + list.width + 10
        y: list.y + list.visibleArea.yPosition * list.height
        width: 3; radius: 1.5
        height: Math.max(24, list.visibleArea.heightRatio * list.height)
        color: theme.palette.inkFaint
    }

    Text {
        textFormat: Text.PlainText
        visible: picker.rows.length === 0
        anchors.horizontalCenter: list.horizontalCenter
        y: list.y + 30
        text: appCatalog.apps.length === 0 ? "Não encontrei programas neste sistema."
                                           : "Nenhum programa com esse nome."
        font.family: theme.fonts.body
        font.pixelSize: theme.layout.settingsTextSize
        color: theme.palette.inkMuted
    }
}
