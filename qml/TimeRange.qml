import QtQuick

// "início – fim" ajustável, sem digitação (dois TimeField). Usado no post-it da
// lupa e no editor que abre ao clicar no horário de uma tarefa. Mudar o início
// move a tarefa (o fim vai junto, mantendo a duração, como no Google Agenda);
// mudar o fim estica ou encolhe, sempre pelo menos agenda.snapMinutes depois do
// início. Tudo dentro da página. Tarefa de uma linha só (showEnd: false) mostra só
// o início. Quem usa decide quando gravar: accepted (Enter) e focusLeft (o foco
// saiu dos dois horários).
Row {
    id: range
    property int editStart: 0          // minutos desde as 00:00
    property int editEnd: 30
    property int activeTime: 0         // 0 = nenhum, 1 = início, 2 = fim
    property int fontSize: 32
    property string seedKey: "range"
    property bool showEnd: true        // false: tarefa de uma linha, só o início

    signal accepted()
    signal focusLeft()

    spacing: 10

    function activate(which, part) {
        activeTime = which
        var f = which === 1 ? startField : endField
        f.part = part
        f.forceActiveFocus()
    }
    function check() {
        if (activeTime && !startField.activeFocus && !endField.activeFocus) focusLeft()
    }

    TimeField {
        id: startField
        objectName: range.objectName + "Start"
        value: range.editStart
        minValue: 0
        maxValue: agenda.pageMinutes - (range.editEnd - range.editStart)
        active: range.activeTime === 1
        fontSize: range.fontSize
        seedKey: range.seedKey + ".start"
        onActivateRequested: range.activeTime = 1
        onEdited: (v) => {
            var dur = range.editEnd - range.editStart
            range.editStart = v
            range.editEnd = v + dur
        }
        onActiveFocusChanged: Qt.callLater(range.check)
        Keys.onReturnPressed: range.accepted()
        Keys.onEnterPressed: range.accepted()
    }
    Text {
        textFormat: Text.PlainText
        visible: range.showEnd
        text: "–"
        anchors.verticalCenter: startField.verticalCenter
        font.family: theme.fonts.display
        font.pixelSize: range.fontSize
        font.bold: true
        color: theme.palette.ink
    }
    TimeField {
        id: endField
        objectName: range.objectName + "End"
        visible: range.showEnd
        value: range.editEnd
        minValue: range.editStart + agenda.snapMinutes
        maxValue: agenda.pageMinutes
        active: range.activeTime === 2
        fontSize: range.fontSize
        seedKey: range.seedKey + ".end"
        onActivateRequested: range.activeTime = 2
        onEdited: (v) => range.editEnd = v
        onActiveFocusChanged: Qt.callLater(range.check)
        Keys.onReturnPressed: range.accepted()
        Keys.onEnterPressed: range.accepted()
    }
}
