import QtQuick
import PaperKit

// "Quer mesmo que eu pare de te lembrar?" (1.1.0, pedido do usuário): ao escolher
// "Mostrar a agenda a cada → nunca" ou ao desligar "Ligar os lembretes". O diferencial da
// agenda é aparecer; se a pessoa não quer isso, o post-it (vermelho, de gênio forte)
// pergunta, com todas as letras, e faz birra embaixo: a provocação muda a cada vez
// (data/birras.json, objeto `sulks`); metade sugere desinstalar.
// Revisto em 2026-12-13 (o usuário rejeitou "Ah, é assim?" + "pode parar de insistir"):
// a pergunta é clara e as respostas dizem o que acontece. Marca-texto vermelho
// (theme.never.dangerMarker) nas que desligam ou desinstalam; o azul fica para o "não".
// Respostas: sim (vindo do "nunca": só nagIntervalMin 0, sem as aparições a cada X horas e
// sem as cutucadas, o aviso antes de cada tarefa continua; vindo da caixa: nagEnabled
// falso), não (vem marcado: Enter sozinho não muda nada) e desinstalar/excluir (2º clique
// confirma; agenda/uninstall.py; some quando não há o que desinstalar). Esc ou clicar
// fora = não.
//
// Uso: neverAsk.ask(veioDoNunca)
Item {
    id: na
    property bool shown: false
    property bool fromNever: false
    property bool confirming: false
    property string error: ""
    property int choice: 0
    property var sulk: ({ text: "" })
    readonly property alias note: note
    readonly property bool canUninstall: uninstaller.available
    readonly property var options: {
        var r = []
        r.push({ key: "quiet", danger: true,
                 label: !fromNever ? "sim, desligar todos os avisos"
                      : prefs.reminderLeadMin >= 0 ? "sim, só me avise na hora das tarefas"
                      : "sim, pode parar" })
        r.push({ key: "cancel", label: "não, pode continuar me lembrando" })
        if (canUninstall)
            r.push({ key: "uninstall", danger: true,
                     label: confirming ? "clique de novo para confirmar"
                          : uninstaller.kind === "appimage" ? "não quero mais: excluir a agenda"
                          : "não quero mais: desinstalar a agenda" })
        return r
    }
    visible: shown

    function ask(never) {
        fromNever = !!never
        confirming = false
        error = ""
        sulk = sulks.next(canUninstall)
        jit.shuffle()
        choice = 1                           // "não"
        shown = true
        note.forceActiveFocus()
    }
    function close() {
        if (!shown) return
        shown = false
        confirming = false
        note.focus = false
    }
    function answer(i) {
        var key = options[i].key
        if (key === "uninstall") {
            if (!confirming) { confirming = true; confirmTimer.restart(); return }
            confirmTimer.stop()
            var err = uninstaller.run()
            if (err) { error = err; confirming = false } else close()
        } else if (key === "quiet") {
            if (fromNever) prefs.nagIntervalMin = 0
            else prefs.nagEnabled = false
            close()
        } else {
            close()
        }
    }
    PostItJitter { id: jit }
    Timer { id: confirmTimer; interval: theme.pending.confirmMs; onTriggered: na.confirming = false }

    MouseArea { anchors.fill: parent; onPressed: na.close() }      // clicar fora = não

    Item {
        id: note
        objectName: "neverNote"
        readonly property var maskMargins: ({ l: 18, t: 18, r: 18, b: 18 })
        width: theme.never.noteW
        // cresce se a provocação ou o aviso do desinstalar pedirem mais linhas
        height: Math.max(theme.never.noteH, body.implicitHeight + theme.never.padTop + theme.never.padBottom)
        anchors.centerIn: parent
        anchors.horizontalCenterOffset: jit.dx
        anchors.verticalCenterOffset: jit.dy

        Keys.onShortcutOverride: (event) => { if (na.shown && event.key === Qt.Key_Escape) event.accepted = true }
        Keys.onEscapePressed: na.close()
        Keys.onUpPressed: na.choice = Math.max(0, na.choice - 1)
        Keys.onDownPressed: na.choice = Math.min(na.options.length - 1, na.choice + 1)
        Keys.onTabPressed: na.choice = (na.choice + 1) % na.options.length
        Keys.onReturnPressed: na.answer(na.choice)
        Keys.onEnterPressed: na.answer(na.choice)

        MouseArea { anchors.fill: parent }       // o post-it não fecha

        StickyNote {
            anchors.fill: parent
            angle: theme.never.angle + jit.da
            color: theme.never.color
            seedKey: "never.note"
        }
        Item {
            anchors.fill: parent
            rotation: theme.never.angle + jit.da
            Column {
                id: body
                x: theme.never.padX
                y: theme.never.padTop
                width: parent.width - 2 * theme.never.padX
                spacing: theme.never.textGap
                Text {                           // a pergunta, com todas as letras
                    textFormat: Text.PlainText
                    objectName: "neverQuestion"
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.WordWrap
                    text: na.fromNever ? "Quer mesmo que eu pare de te lembrar?"
                                       : "Quer mesmo desligar todos os meus avisos?"
                    font.family: theme.fonts.display
                    font.bold: true
                    font.pixelSize: theme.never.titleSize
                    lineHeight: 0.9
                    color: theme.palette.ink
                }
                Text {                           // a birra
                    textFormat: Text.PlainText
                    objectName: "neverText"
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.WordWrap
                    text: na.sulk.text
                    font.family: theme.fonts.body
                    font.pixelSize: theme.never.textSize
                    color: theme.palette.ink
                }
                Item { width: 1; height: theme.never.choicesGap - 2 * body.spacing }
                Column {
                    width: parent.width
                    spacing: theme.never.choiceGap
                    Repeater {
                        model: na.options
                        delegate: MarkerAction {
                            required property var modelData
                            required property int index
                            anchors.horizontalCenter: parent.horizontalCenter
                            objectName: "never." + modelData.key
                            text: modelData.label
                            font.pixelSize: theme.never.choiceSize
                            font.bold: modelData.key === "uninstall"
                            seedKey: "never.mark." + modelData.key
                            markerColor: modelData.danger ? theme.never.dangerMarker : prefs.markerColor
                            marked: na.choice === index
                            onEntered: na.choice = index
                            onClicked: na.answer(index)
                        }
                    }
                }
                Text {
                    textFormat: Text.PlainText
                    // só com "desinstalar" escolhido (o resto do post-it é birra, não manual);
                    // o lugar fica reservado para o post-it não mudar de altura
                    visible: na.error !== "" || na.canUninstall
                    opacity: na.error !== "" || na.options[na.choice].key === "uninstall" ? 1 : 0
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.WordWrap
                    text: na.error !== "" ? na.error
                        : uninstaller.kind === "appimage"
                          ? "Excluir apaga o arquivo da agenda. Suas tarefas continuam guardadas."
                          : "O Windows ainda vai confirmar e perguntar se apaga as suas tarefas."
                    font.family: theme.fonts.body
                    font.pixelSize: theme.never.noteSize
                    color: na.error !== "" ? theme.palette.accent : theme.palette.inkMuted
                }
            }
        }
    }
}
