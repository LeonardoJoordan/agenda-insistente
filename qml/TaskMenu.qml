import QtQuick
import PaperKit

// Botão direito numa tarefa (2026-12-16): as mesmas ações da ficha (TaskCard), ao lado do
// mouse. Um pedacinho de papel, sem véu. Clique numa ação, ou ↑/↓ e Enter; Esc ou clicar
// fora fecha. Cada ação tem o símbolo na frente (pedido do usuário: quem já conhece acha pela
// imagem, sem ler): os mesmos da ficha e da folha. Caixa e ✱ mostram como a tarefa vai ficar.
// Evento do Google não tem menu (só leitura): abre só a ficha.
Item {
    id: tm
    required property var page             // DailyPage
    required property var sheet            // TaskCard (a ficha da mesma tarefa, já aberta)
    property bool shown: false
    property int choice: -1
    property string itemId: ""
    property var actions: []
    property real atX: 0
    property real atY: 0
    readonly property alias card: card
    signal repeatRequested(string itemId)
    visible: shown

    function open(id, item, x, y) {
        var i = agenda.itemInfo(id)
        if (!i.itemId || i.readonly) return
        itemId = i.itemId
        actions = [{ what: "edit", glyph: "pencil", label: "editar o texto" },
                   { what: "done", on: !i.done, label: i.done ? "desmarcar como concluída" : "concluir" },
                   { what: "important", on: !i.important, label: i.important ? "tirar o destaque" : "destacar" },
                   { what: "time", glyph: "clock", label: "mudar o horário" },
                   { what: "date", glyph: "calendar", label: "mudar a data" },
                   { what: "repeat", glyph: "repeat", label: i.recurring ? "mudar a repetição…" : "repetir…" },
                   { what: "erase", glyph: "eraser", label: "apagar…", danger: true }]
        var p = item.mapToItem(tm, x, y)
        atX = p.x; atY = p.y
        choice = -1
        shown = true
        card.forceActiveFocus()
    }
    function close() {
        if (!shown) return
        shown = false
        card.focus = false
    }
    function run(i) {
        if (i < 0 || i >= actions.length) return
        var what = actions[i].what, id = itemId
        close()
        // a tarefa pode ter sido recriada enquanto o menu estava aberto: acha pelo id
        Qt.callLater(function() {
            if (what === "time") { sheet.open(id); sheet.editTime() }
            else if (what === "date") { sheet.open(id); sheet.editDate() }
            else if (what === "repeat") tm.repeatRequested(id)
            else { var t = page.taskOf(id); if (t) t.act(what) }
        })
    }

    MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; onPressed: tm.close() }

    PaperCard {
        id: card
        objectName: "taskMenuCard"
        seedKey: "taskmenu.card"
        readonly property real padX: theme.card.menuPadX
        width: list.implicitWidth + 2 * padX
        height: list.implicitHeight + 2 * theme.card.menuPadY
        // ao lado do mouse; sem espaço, do outro lado ou mais para cima
        x: tm.atX + 6 + width + shadowMargin <= tm.width ? tm.atX + 6 : Math.max(shadowMargin, tm.atX - 6 - width)
        y: Math.max(shadowMargin, Math.min(tm.height - height - shadowMargin, tm.atY - 4))

        Keys.onShortcutOverride: (event) => { if (tm.shown && event.key === Qt.Key_Escape) event.accepted = true }
        Keys.onEscapePressed: tm.close()
        Keys.onUpPressed: tm.choice = (tm.choice <= 0 ? tm.actions.length : tm.choice) - 1
        Keys.onDownPressed: tm.choice = (tm.choice + 1) % tm.actions.length
        Keys.onReturnPressed: tm.run(tm.choice)
        Keys.onEnterPressed: tm.run(tm.choice)

        MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons }   // o papel não fecha

        Column {
            id: list
            x: card.padX
            y: theme.card.menuPadY
            spacing: theme.card.menuGap
            Repeater {
                model: tm.actions
                delegate: MarkerAction {
                    id: action
                    required property var modelData
                    required property int index
                    areaName: "menu." + modelData.what
                    text: modelData.label
                    font.pixelSize: theme.card.menuSize
                    leftPadding: theme.card.menuIcon + theme.card.menuIconGap   // o símbolo também é clicável
                    seedKey: "taskmenu." + modelData.what
                    danger: !!modelData.danger
                    marked: tm.choice === index
                    onEntered: tm.choice = index
                    onClicked: tm.run(index)
                    Item {
                        objectName: "menu.icon." + action.modelData.what
                        width: theme.card.menuIcon; height: width
                        anchors.verticalCenter: parent.verticalCenter
                        InkGlyph {
                            visible: !!action.modelData.glyph
                            anchors.fill: parent
                            glyph: action.modelData.glyph || ""
                            tone: "ink"
                            seedKey: action.seedKey + ".icon"
                        }
                        InkBox {
                            visible: action.modelData.what === "done"
                            anchors.fill: parent
                            checked: !!action.modelData.on
                            tone: "ink"
                            seedKey: action.seedKey + ".icon"
                        }
                        InkStar {
                            visible: action.modelData.what === "important"
                            anchors.fill: parent
                            active: !!action.modelData.on
                            seedKey: action.seedKey + ".icon"
                        }
                    }
                }
            }
        }
    }
}
