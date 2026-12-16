import QtQuick
import PaperKit

// Janela sem bordas e transparente: só as folhas aparecem.
// Tudo é desenhado num "canvas" lógico de tamanho fixo, escalado por shell.scale.
Window {
    id: win
    readonly property real canvasW: theme.layout.canvasW
    readonly property real canvasH: theme.layout.canvasH

    width: Math.ceil(canvasW * shell.scale)
    height: Math.ceil(canvasH * shell.scale)
    color: "transparent"
    flags: Qt.Window | Qt.FramelessWindowHint
           | (shell.alwaysOnTop || shell.popupActive ? Qt.WindowStaysOnTopHint : 0)
    title: "Agenda"
    visible: false

    Connections {
        target: shell
        function onScaleChanged() { renderTimer.restart(); win.updateMask() }
    }
    // Enquanto o tamanho muda, as texturas antigas são só escaladas;
    // ao parar, elas são regeneradas na resolução nova.
    Timer { id: renderTimer; interval: 150; onTriggered: shell.renderScale = shell.scale }

    Item {
        id: canvas
        width: win.canvasW
        height: win.canvasH
        scale: shell.scale
        transformOrigin: Item.TopLeft

        DailyPage {
            id: agendaPage; objectName: "agendaPage"; x: 70; y: 30; width: 690; height: 945
            veil: win.veiled ? 1 : 0     // véu branco: esmaece sem ficar transparente
            interactive: !win.veiled && !scopeAsk.shown && !taskDrag.dragging && !taskMenu.shown
                         && !resizing
            Behavior on veil { NumberAnimation { duration: theme.zoom.fadeMs } }
            onCardRequested: (id) => taskCard.open(id)
            onMenuRequested: (id, item, x, y) => taskMenu.open(id, item, x, y)
            onTimeEditRequested: (id, anchor, sc) => timeEdit.open(id, anchor, sc)
            onPendingRequested: pending.open()
            onFlagVisibleChanged: win.updateMask()
        }
        CalendarNote {
            id: calendarNote; x: 830; y: 62; width: 370; height: 315
            veil: win.veiled ? 1 : 0     // véu branco: esmaece sem ficar transparente
            Behavior on veil { NumberAnimation { duration: theme.zoom.fadeMs } }
        }
        UpcomingNote {
            id: upcomingNote; x: 830; y: 435; width: 370; height: 540
            pitch: agendaPage.pitch      // mesma pauta da agenda
            veil: win.veiled ? 1 : 0     // véu branco: esmaece sem ficar transparente
            Behavior on veil { NumberAnimation { duration: theme.zoom.fadeMs } }
        }

        // ficha da tarefa clicada, colada por cima das "Próximas tarefas"
        TaskCard {
            id: taskCard
            objectName: "taskCard"
            anchors.fill: parent
            page: agendaPage
            calendar: calendarNote
            over: upcomingNote
            veil: win.veiled ? 1 : 0
            Behavior on veil { NumberAnimation { duration: theme.zoom.fadeMs } }
            onShownChanged: win.updateMask()
            onPlaced: win.updateMask()
            onRepeatRequested: (id) => repeatNote.open(id)
        }

        // ajuste de horário no lugar (clique no horário de uma tarefa)
        TimeEditor {
            id: timeEdit
            objectName: "timeEdit"
            anchors.fill: parent
            onShownChanged: win.updateMask()
        }

        // post-it das pendentes (marcador vermelho da folha)
        PendingNote {
            id: pending
            objectName: "pending"
            anchors.fill: parent
            onShownChanged: win.updateMask()
        }

        // post-it "Repetir" (pela ficha ou pelo botão direito)
        RepeatNote {
            id: repeatNote
            objectName: "repeatNote"
            anchors.fill: parent
            onShownChanged: win.updateMask()
        }

        // arrastar uma tarefa: outro horário (na folha) ou outro dia (no calendário)
        TaskDrag {
            id: taskDrag
            objectName: "taskDrag"
            anchors.fill: parent
            page: agendaPage
            calendar: calendarNote
            onPhaseChanged: win.updateMask()
        }

        // botão direito numa tarefa: as ações da ficha ao lado do mouse
        TaskMenu {
            id: taskMenu
            objectName: "taskMenu"
            anchors.fill: parent
            page: agendaPage
            sheet: taskCard
            onShownChanged: win.updateMask()
            onRepeatRequested: (id) => repeatNote.open(id)
        }

        // "só este dia / este e os próximos": antes de editar uma tarefa que repete.
        // Por cima de tudo; qualquer componente
        // da janela chama scopeAsk.ask(…).
        ScopeAsk {
            id: scopeAsk
            objectName: "scopeAsk"
            anchors.fill: parent
            onShownChanged: win.updateMask()
        }

        // texto explicativo dos ícones (TipHover): por cima de tudo, menos das perguntas
        HoverTip {
            id: hoverTip
            objectName: "hoverTip"
            anchors.fill: parent
            z: 1
            onActiveChanged: win.updateMask()
            onPlaced: win.updateMask()
        }

        // "Apagar esta tarefa?": a ficha, o botão direito e o Delete chamam eraseAsk.ask(…)
        EraseAsk {
            id: eraseAsk
            objectName: "eraseAsk"
            anchors.fill: parent
            onShownChanged: win.updateMask()
        }

        // cutucada: a agenda apareceu "do nada" (agenda/reminders.py)
        NudgeNote {
            id: nudge
            objectName: "nudge"
            anchors.fill: parent
            onShownChanged: win.updateMask()
            onWriteRequested: agendaPage.writeNow()
        }
        Connections { target: reminders; function onNudgeRequested(text) { nudge.open(text) } }

        // "Ei! Espera aí.": pedir para a agenda nunca aparecer (preferências chamam neverAsk.ask)
        NeverAsk {
            id: neverAsk
            objectName: "neverAsk"
            anchors.fill: parent
            onShownChanged: win.updateMask()
        }
    }
    // trocar de janela (clicar fora do app) fecha o post-it; a cutucada não (ela pode ter
    // aparecido sem foco) nem o "Ei! Espera aí" (uma decisão que a pessoa ainda vai tomar)
    onActiveChanged: if (!active) { if (taskDrag.dragging) taskDrag.abort(); scopeAsk.cancel(); eraseAsk.close(); taskMenu.close(); taskCard.commit(); timeEdit.close(true); pending.close(); repeatNote.close() }
    readonly property bool veiled: timeEdit.shown || pending.shown || repeatNote.shown
                                   || eraseAsk.shown || nudge.shown || neverAsk.shown

    // A máscara define onde a janela existe: fora das folhas, o clique
    // passa para o que estiver atrás.
    function updateMask() {
        // arrastando uma tarefa: a tirinha passa pelo vão entre as folhas
        if (taskDrag.dragging) { shell.setMask([Qt.rect(0, 0, win.width, win.height)]); return }
        var rects = []
        // aberto, o post-it entra na máscara: ele fica em parte sobre o vão entre as folhas
        var sheets = [agendaPage, calendarNote, upcomingNote]
        if (taskCard.shown) sheets.push(taskCard.note)
        if (taskMenu.shown) sheets.push(taskMenu.card)
        if (timeEdit.shown) sheets.push(timeEdit.card)
        if (pending.shown) sheets.push(pending.note)
        if (repeatNote.shown) sheets.push(repeatNote.note)
        if (scopeAsk.shown) sheets.push(scopeAsk.card)
        if (eraseAsk.shown) sheets.push(eraseAsk.card)
        if (nudge.shown) sheets.push(nudge.note)
        if (neverAsk.shown) sheets.push(neverAsk.note)
        if (hoverTip.active) sheets.push(hoverTip.card)
        if (agendaPage.flag.visible) sheets.push(agendaPage.flag)   // sai pela borda da folha
        for (const it of sheets) {
            var m = it.maskMargins
            var p = it.mapToItem(null, -m.l, -m.t)
            rects.push(Qt.rect(p.x, p.y, (it.width + m.l + m.r) * shell.scale,
                               (it.height + m.t + m.b) * shell.scale))
        }
        shell.setMask(rects)
    }
    Component.onCompleted: updateMask()
    // qualquer clique esconde o texto explicativo (ele volta ao parar o mouse de novo)
    Connections { target: shell; function onWindowPressed(x, y) { hoverTip.hide(null) } }

    Shortcut { sequence: "Alt+Left"; onActivated: agenda.shiftDay(-1) }
    Shortcut { sequence: "Alt+Right"; onActivated: agenda.shiftDay(1) }
    Shortcut { sequence: "Alt+Home"; onActivated: agenda.goToday() }
    Shortcut { sequences: ["Ctrl+=", "Ctrl++"]; onActivated: shell.scaleAround(shell.scale + 0.05) }
    Shortcut { sequence: "Ctrl+-"; onActivated: shell.scaleAround(shell.scale - 0.05) }
    Shortcut { sequence: "Ctrl+0"; onActivated: shell.scaleAround(1.0) }
    Shortcut { sequence: "Ctrl+Q"; onActivated: Qt.quit() }
}
