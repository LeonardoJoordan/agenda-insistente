import QtQuick
import PaperKit

// Ajuste de horário no lugar: clicar no horário pequeno de uma tarefa (linha ou
// bloco) abre, em cima dele, o mesmo "início – fim" do post-it, no tamanho
// grande (tarefa de uma linha: só o início), sobre um pedacinho de papel; as folhas ganham o véu branco (Main.qml)
// para dar ênfase ao ajuste. Já abre com a hora do início em ajuste.
// Enter ou clicar fora grava; Esc cancela.
Item {
    id: te
    property bool shown: false
    property string itemId: ""
    property string scope: "day"       // tarefa que repete: só este dia ou este e os próximos
    property int start: 0              // intervalo gravado (minutos desde as 00:00)
    property int end: 30
    property real anchorX: 0           // canto esquerdo e centro vertical do horário clicado
    property real anchorY: 0
    readonly property alias card: card
    visible: shown

    function open(id, anchor, scope) {
        var info = agenda.itemInfo(id)
        if (!info.itemId) return
        itemId = info.itemId
        te.scope = scope || "day"
        start = info.start; end = info.end
        times.editStart = start; times.editEnd = end
        times.showEnd = end - start > agenda.minutesPerLine   // uma linha só: só o início
        var p = anchor.mapToItem(te, 0, anchor.height / 2)
        anchorX = p.x; anchorY = p.y
        shown = true
        times.activate(1, 0)
    }
    function close(save) {
        if (!shown) return
        shown = false
        if (save && (times.editStart !== start || times.editEnd !== end))
            agenda.setItemTimes(itemId, times.editStart, times.editEnd, te.scope)
        times.activeTime = 0
    }

    MouseArea { anchors.fill: parent; onClicked: te.close(true) }   // clicar fora grava
    Shortcut { sequence: "Esc"; enabled: te.shown; onActivated: te.close(false) }

    PaperCard {
        id: card
        objectName: "timeEditCard"
        seedKey: "timeedit.card"
        readonly property real padX: 18
        width: times.implicitWidth + 2 * padX
        height: 106
        // o primeiro dígito cai onde estava o horário pequeno; sem sair do app
        x: Math.max(shadowMargin, Math.min(te.width - width - shadowMargin, te.anchorX - padX))
        y: Math.max(shadowMargin, Math.min(te.height - height - shadowMargin, te.anchorY - height / 2))

        MouseArea { anchors.fill: parent; onClicked: times.activeTime || times.activate(1, 0) }

        TimeRange {
            id: times
            objectName: "timeEditRange"
            anchors.centerIn: parent
            seedKey: "timeedit"
            onAccepted: te.close(true)
        }
    }
}
