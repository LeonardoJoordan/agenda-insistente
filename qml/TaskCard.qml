import QtQuick
import PaperKit

// Ficha da tarefa (2026-12-16, pedido do usuário): um post-it colado por cima do bilhete
// "Próximas tarefas" quando se clica numa tarefa, num bloco ou num evento do Google. Tudo o
// que se faz com a tarefa fica aqui, e as linhas da agenda ficam limpas: horário, data,
// texto inteiro, local, detalhes, concluir, destacar, repetir e apagar.
//
// Não bloqueia nada (sem véu): dá para clicar em outra tarefa, e a ficha passa a ser a dela.
// Some com o ×, Esc, um clique fora ou sozinha, depois de prefs.cardIdleSec sem uso; o
// bilhete de baixo volta a aparecer. Fechar grava o que estiver em edição.
//
// Cada campo grava ao sair dele (Enter também, no texto e no local); Esc desfaz. Tarefa que
// repete: em vez de uma pergunta a cada mudança, a escolha "só este dia / este e os
// próximos" fica no alto e vale para tudo na ficha. A data muda só aquela vez.
// Evento do Google: só leitura.
Item {
    id: tc
    required property var page             // DailyPage
    required property var calendar         // CalendarNote
    required property var over             // o bilhete que ela cobre (UpcomingNote)
    property real veil: 0                  // 0–1: véu branco (post-it ou pergunta por cima)
    property bool shown: false
    property string itemId: ""
    property var info: ({})                // agenda.itemInfo
    property string scope: "day"
    property bool picking: false           // escolhendo a data (o mês no lugar do texto)
    readonly property bool locked: !!info.readonly
    readonly property bool recurring: !!info.recurring
    readonly property alias note: note
    // um campo da ficha em edição: os atalhos da tarefa selecionada (DailyPage) esperam
    readonly property bool typing: titleEdit.activeFocus || placeEdit.activeFocus
                                   || detailsEdit.activeFocus || times.activeTime !== 0
    // qualquer campo de texto da janela em edição: o Esc é dele
    readonly property bool textFocus: {
        var f = tc.Window.activeFocusItem
        return !!f && f.cursorPosition !== undefined
    }
    signal placed()                        // mudou de lugar: a máscara acompanha
    signal repeatRequested(string itemId)
    visible: shown

    PostItJitter { id: jit }
    function open(id) {
        closeSoon.stop()
        if (shown && agenda.resolveId(itemId) === id) { touch(); return }
        if (shown) commit()
        itemId = id
        scope = "day"
        picking = false
        times.activeTime = 0
        if (!load(true)) return
        jit.shuffle()
        shown = true
        touch()
        placed()
    }
    function close() {
        closeSoon.stop(); idle.stop()
        if (!shown) return
        commit()
        times.activeTime = 0
        shown = false
    }
    // fechar pela própria ficha (×, Esc, tempo): a tarefa deixa de estar selecionada
    function dismiss() {
        close()
        page.selectedId = ""
    }
    // para o menu do botão direito: abre já no ajuste
    function editTime() { picking = false; times.activate(1, 0) }
    function editDate() { if (!picking) toggleMonth() }
    function toggleMonth() {
        commit()
        blank.forceActiveFocus()
        picking = !picking
        if (picking) month.show(info.date)
    }

    // ---- ler
    function load(force) {
        var i = agenda.itemInfo(itemId)
        if (!i.itemId) { shown = false; return false }        // apagada
        itemId = i.itemId                 // um dia de série ganha id ao ser gravado
        info = i
        put(titleEdit, i.title, force)
        put(placeEdit, i.location, force)
        put(detailsEdit, i.details, force)
        if (force || !times.activeTime) {
            times.editStart = i.start; times.editEnd = i.end
            times.showEnd = i.end - i.start > agenda.lineLimit   // uma linha só: só o início
        }
        return true
    }
    // recarregar não passa por cima do que está sendo escrito
    function put(f, v, force) {
        if (!force && f.text !== f.loaded) return
        if (f.text !== v) f.text = v
        f.loaded = f.text
    }
    Connections { target: agenda; function onDayChanged() { if (tc.shown) tc.load(false) } }

    // ---- gravar (recria os delegados da página: sempre depois do tratador atual)
    function later(fn) {
        var id = itemId, ag = agenda
        Qt.callLater(function() { fn(ag.resolveId(id)) })
    }
    function commit() { commitTime(); commitTitle(); commitPlace(); commitDetails() }
    function commitTime() {
        times.activeTime = 0
        if (locked || !info.itemId) return
        var s = times.editStart, e = times.editEnd, sc = scope
        if (s === info.start && e === info.end) return
        later(function(id) { agenda.setItemTimes(id, s, e, sc) })
    }
    function commitTitle() {
        var t = titleEdit.text.replace(/\s+/g, " ").trim(), sc = scope
        // vazio não apaga a tarefa (para isso há a borracha): volta o texto de antes
        if (locked || t === "" || t === titleEdit.loaded) { titleEdit.text = titleEdit.loaded; return }
        titleEdit.text = t; titleEdit.loaded = t
        later(function(id) { agenda.setItemTitle(id, t, sc) })
    }
    function commitPlace() {
        var t = placeEdit.text.replace(/\s+/g, " ").trim(), sc = scope
        if (locked || t === placeEdit.loaded) { placeEdit.text = placeEdit.loaded; return }
        placeEdit.text = t; placeEdit.loaded = t
        later(function(id) { agenda.setItemInfo(id, "location", t, sc) })
    }
    function commitDetails() {
        var t = detailsEdit.text.trim(), sc = scope
        if (locked || t === detailsEdit.loaded) { detailsEdit.text = detailsEdit.loaded; return }
        detailsEdit.text = t; detailsEdit.loaded = t
        later(function(id) { agenda.setItemInfo(id, "details", t, sc) })
    }
    function moveTo(iso) {
        picking = false
        if (iso === info.date) return
        calendar.flash(iso)
        later(function(id) { agenda.moveToDay(id, iso) })
    }

    // ---- sumir sozinha
    function touch() { idle.restart() }
    Timer {
        id: idle
        objectName: "cardIdle"
        interval: prefs.cardIdleSec * 1000
        onTriggered: tc.page.interactive ? tc.dismiss() : restart()   // pergunta aberta: espera
    }
    // Clicar fora fecha, mas com um instante de espera: se o clique for em outra tarefa, a
    // ficha só troca de dono, sem piscar o bilhete de baixo. Com o botão apertado numa
    // tarefa (clique demorado, arrasto), espera também.
    Timer {
        id: closeSoon
        interval: theme.card.graceMs
        onTriggered: taskDrag.phase !== "" || tc.page.resizing ? restart() : tc.close()
    }
    function hit(x, y) { return shown && note.contains(note.mapFromItem(null, x, y)) }
    Connections {
        target: shell
        function onWindowPressed(x, y) {
            if (!tc.shown || !tc.page.interactive) return
            if (tc.hit(x, y) || tc.page.onTask(tc.itemId, x, y)) tc.touch()
            else closeSoon.restart()
        }
    }
    Shortcut {
        sequence: "Esc"
        enabled: tc.shown && tc.page.interactive && !tc.page.settingsOpen && !tc.textFocus
        onActivated: {
            if (times.activeTime) {
                times.editStart = tc.info.start; times.editEnd = tc.info.end
                times.activeTime = 0
                blank.forceActiveFocus()
            } else if (tc.picking) tc.picking = false
            else tc.dismiss()
        }
    }

    function dateText(iso) {
        if (!iso) return ""
        var p = iso.split("-"), d = new Date(+p[0], +p[1] - 1, +p[2])
        var wd = ["domingo", "segunda", "terça", "quarta", "quinta", "sexta", "sábado"][d.getDay()]
        var mo = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
                  "setembro", "outubro", "novembro", "dezembro"][d.getMonth()]
        var y = p[0] === agenda.todayIso.slice(0, 4) ? "" : " de " + p[0]
        return wd + ", " + d.getDate() + " de " + mo + y
    }

    // um campo de texto sobre a pauta: a 1ª linha pousa na 1ª linha do campo
    component Field: TextEdit {
        id: fld
        property string loaded: ""        // o que está gravado
        property int maxLength: agenda.maxTitle
        property string hint: ""
        property var nextField: null      // Tab e Shift+Tab (nos detalhes, Tab é do texto)
        property var prevField: null
        signal commitRequested()
        width: parent.width
        y: body.pitch - theme.card.baselineInset - baselineOffset
        wrapMode: TextEdit.Wrap
        textFormat: TextEdit.PlainText
        font.family: theme.fonts.body
        font.pixelSize: body.textSize
        color: theme.palette.ink
        selectionColor: theme.palette.highlight
        selectedTextColor: theme.palette.ink
        selectByMouse: true
        readOnly: tc.locked
        onTextChanged: { if (length > maxLength) remove(maxLength, length); tc.touch() }
        onActiveFocusChanged: if (!activeFocus) commitRequested()
        Keys.onShortcutOverride: (event) => { if (event.key === Qt.Key_Escape) event.accepted = true }
        Keys.onEscapePressed: { text = loaded; blank.forceActiveFocus() }
        Keys.onTabPressed: (event) => { if (nextField) nextField.forceActiveFocus(); else event.accepted = false }
        Keys.onBacktabPressed: (event) => { if (prevField) prevField.forceActiveFocus(); else event.accepted = false }
        // Links: sublinhados (LinkInk) e, fora da edição, um clique abre o navegador. Com o
        // campo em edição o clique põe o cursor; aí é Ctrl+clique.
        LinkInk { document: fld.textDocument; color: theme.palette.link }
        readonly property var links: agenda.links(text)
        function linkAt(x, y) {
            if (!links.length) return null
            var pos = positionAt(x, y), r = positionToRectangle(pos)
            if (y < r.y || y > r.y + r.height || Math.abs(x - r.x) > font.pixelSize * 0.7) return null
            for (var i = 0; i < links.length; i++)
                if (pos >= links[i].start && pos <= links[i].end) return links[i]
            return null
        }
        MouseArea {
            id: linkArea
            objectName: fld.objectName + "Link"
            anchors.fill: parent
            enabled: fld.links.length > 0
            visible: enabled
            hoverEnabled: true
            property bool ctrl: false
            readonly property var link: containsMouse && (!fld.activeFocus || tc.locked || ctrl)
                                        ? fld.linkAt(mouseX, mouseY) : null
            readonly property string host: link ? link.host : ""
            onHostChanged: host ? hoverTip.show(linkArea, "Abrir no navegador: " + host) : hoverTip.hide(linkArea)
            cursorShape: link ? Qt.PointingHandCursor : Qt.IBeamCursor
            onPositionChanged: (mouse) => ctrl = !!(mouse.modifiers & Qt.ControlModifier)
            onPressed: (mouse) => {
                ctrl = !!(mouse.modifiers & Qt.ControlModifier)
                if (!link) mouse.accepted = false        // fora de um link, o clique é do texto
            }
            onClicked: if (link) { tc.touch(); agenda.openLink(link.url) }
        }
        Text {
            textFormat: Text.PlainText
            visible: fld.text === "" && !fld.activeFocus && !tc.locked
            text: fld.hint
            font: fld.font
            color: theme.palette.inkFaint
        }
    }
    component FieldLabel: Text {
        textFormat: Text.PlainText
        property int line: 0               // linha da pauta em que fica
        anchors.baseline: parent.top
        anchors.baselineOffset: (line + 1) * body.pitch - theme.card.baselineInset
        font.family: theme.fonts.body
        font.pixelSize: theme.card.labelSize
        color: theme.palette.inkMuted
    }
    // uma ação embaixo: desenho e, sob ele, a palavra
    component Tool: Item {
        id: tool
        property string label: ""
        property string tip: ""
        property bool danger: false
        property bool on: false
        readonly property bool hot: toolArea.containsMouse
        default property alias icon: slot.data
        signal clicked()
        width: theme.card.toolW
        height: theme.card.toolH
        Item {
            id: slot
            width: theme.card.iconSize; height: theme.card.iconSize
            anchors.horizontalCenter: parent.horizontalCenter
        }
        Text {
            textFormat: Text.PlainText
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            text: tool.label
            font.family: theme.fonts.body
            font.pixelSize: theme.card.labelSize
            color: tool.hot ? (tool.danger ? theme.palette.accent : theme.palette.ink)
                            : tool.on ? theme.palette.ink : theme.palette.inkMuted
        }
        MouseArea {
            id: toolArea
            objectName: tool.objectName + "Area"
            anchors.fill: parent
            anchors.margins: -3
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onContainsMouseChanged: containsMouse ? hoverTip.show(tool, tool.tip) : hoverTip.hide(tool)
            onClicked: { tc.commit(); tool.clicked() }
        }
    }

    Item {
        id: note
        objectName: "taskCardNote"
        readonly property var maskMargins: ({ l: 16, t: 26, r: 22, b: 24 })
        x: tc.over.x + theme.card.dx + jit.dx * theme.card.jitter
        y: tc.over.y + theme.card.dy + jit.dy * theme.card.jitter
        width: tc.over.width
        height: tc.over.height - theme.card.shorter

        Item { id: blank }                 // quem segura o foco quando nenhum campo está em edição
        // o papel: clicar nele sai do campo em edição (e grava)
        MouseArea { anchors.fill: parent; onPressed: blank.forceActiveFocus() }
        HoverHandler { onPointChanged: tc.touch() }

        PaperSheet {
            shadow: theme.cardShadow
            x: -28; y: -28
            width: note.width + 56; height: note.height + 56
            bleed: 28
            seedKey: "note.card"
        }
        // destacada: marca-texto por dentro de toda a borda, como nos blocos
        MarkerFrame {
            objectName: "cardFrame"
            visible: !!tc.info.important
            anchors.fill: parent
            anchors.margins: -1
            customColor: prefs.markerColor
            seedKey: "card.frame"
        }
        Tape {
            width: 150; height: 46
            anchors.horizontalCenter: parent.horizontalCenter
            y: -24
            angle: -1.6 + 2 * jit.da       // a fita cai diferente a cada vez
            seedKey: "tape.card"
            z: 2
            veil: tc.veil * theme.zoom.veilOpacity
        }
        InkGlyph {
            objectName: "cardClose"
            glyph: "close"
            width: theme.card.closeSize; height: theme.card.closeSize
            x: note.width - width - 14; y: 16
            tone: closeTip.hovered ? "ink" : "inkFaint"
            seedKey: "card.close"
            TapHandler { onTapped: tc.dismiss() }
            TipHover { id: closeTip; tip: "Tirar este bilhete" }
        }

        // ---- quando
        TimeRange {
            id: times
            objectName: "cardRange"
            visible: !tc.locked
            anchors.horizontalCenter: parent.horizontalCenter
            y: theme.card.timeY
            fontSize: theme.card.timeSize
            seedKey: "card"
            onAccepted: { tc.commitTime(); blank.forceActiveFocus() }
            onFocusLeft: tc.commitTime()
            onEditStartChanged: tc.touch()
            onEditEndChanged: tc.touch()
        }
        Text {                             // Google: quando acontece, inclusive em vários dias
            textFormat: Text.PlainText
            objectName: "cardWhen"
            visible: tc.locked
            anchors.horizontalCenter: parent.horizontalCenter
            y: theme.card.timeY
            width: note.width - 80
            height: theme.card.dateY - theme.card.timeY - 4
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            fontSizeMode: Text.Fit
            minimumPixelSize: 16
            text: tc.info.when || ""
            font.family: theme.fonts.display
            font.pixelSize: theme.card.timeSize
            color: theme.palette.title
        }
        MarkerAction {
            id: dateAction
            objectName: "cardDate"
            areaName: "cardDateArea"
            enabled: !tc.locked
            anchors.horizontalCenter: parent.horizontalCenter
            y: theme.card.dateY
            text: tc.dateText(tc.info.date)
            font.family: theme.fonts.display
            font.pixelSize: theme.card.dateSize
            color: hovered || tc.picking ? theme.palette.ink : theme.palette.inkMuted
            marked: hovered || tc.picking
            seedKey: "card.date"
            onHoveredChanged: hovered && !tc.locked ? hoverTip.show(dateAction, "Mudar a data") : hoverTip.hide(dateAction)
            onClicked: tc.toggleMonth()
        }

        // ---- tarefa que repete: a regra e até onde vão as mudanças
        Column {
            id: repeatRows
            visible: tc.recurring
            anchors.horizontalCenter: parent.horizontalCenter
            y: theme.card.repeatY
            spacing: 3
            Row {
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: 4
                InkGlyph {
                    glyph: "repeat"
                    width: 15; height: 15
                    anchors.verticalCenter: parent.verticalCenter
                    seedKey: "card.repeatSign"
                }
                Text {
                    textFormat: Text.PlainText
                    text: tc.info.repeatText || ""
                    width: Math.min(implicitWidth, note.width - 90)
                    elide: Text.ElideRight
                    font.family: theme.fonts.body
                    font.pixelSize: theme.card.scopeSize
                    color: theme.palette.inkMuted
                }
            }
            Row {
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: 14
                Text {
                    textFormat: Text.PlainText
                    text: tc.picking ? "a data muda só desta vez"
                                     : tc.info.canFollow ? "alterar:" : "as mudanças valem só para este dia"
                    font.family: theme.fonts.body
                    font.pixelSize: theme.card.scopeSize
                    color: theme.palette.inkMuted
                }
                Repeater {
                    model: tc.info.canFollow && !tc.picking
                           ? [{ value: "day", label: "só este dia" },
                              { value: "following", label: "este e os próximos" }] : []
                    delegate: MarkerAction {
                        required property var modelData
                        areaName: "cardScope." + modelData.value
                        text: modelData.label
                        font.pixelSize: theme.card.scopeSize
                        seedKey: "card.scope." + modelData.value
                        marked: tc.scope === modelData.value
                        color: marked || hovered ? theme.palette.ink : theme.palette.inkMuted
                        // o que já estava escrito vale para a escolha de antes
                        onClicked: { tc.commit(); tc.scope = modelData.value; tc.touch() }
                    }
                }
            }
        }

        // ---- mudar a data: o mês no lugar do texto
        MiniMonth {
            id: month
            objectName: "cardMonth"
            visible: tc.picking
            x: 52
            y: body.y + 12
            width: note.width - 104
            seedKey: "card.month"
            onPicked: (iso) => tc.moveTo(iso)
        }

        // ---- o texto, o local e os detalhes, sobre uma pauta só. A coluna da esquerda é
        // como a das horas na agenda: a caixa e o nome de cada parte.
        Item {
            id: body
            visible: !tc.picking
            readonly property int textSize: Math.max(theme.card.textSize, theme.layout.bodySize)
            readonly property real pitch: fm.lineSpacing      // a quebra do texto pousa nas linhas
            x: theme.card.padX
            y: tc.recurring ? theme.card.bodyYRepeat : theme.card.bodyY
            width: note.width - 2 * x
            height: tools.y - theme.card.toolGap - y
            readonly property int rows: Math.floor(height / pitch)
            readonly property real textX: theme.card.labelW
            readonly property int titleRows: Math.max(1, Math.min(titleEdit.lineCount, rows - 4))
            readonly property int placeRows: Math.max(1, Math.min(placeEdit.lineCount, 3))
            readonly property int detailRow: titleRows + placeRows
            FontMetrics { id: fm; font: titleEdit.font }

            RuledLines {
                x: -4; y: -4
                width: body.width + 8
                height: body.rows * body.pitch + 8
                count: body.rows
                pitch: body.pitch
                majors: [0, body.titleRows, body.detailRow, body.rows]
                minorInset: body.textX
                seedKey: "card.rules"
            }

            InkBox {
                objectName: "cardBox"
                visible: !tc.locked
                width: theme.card.boxSize; height: theme.card.boxSize
                x: 4
                y: body.pitch - theme.card.baselineInset - height + 2
                checked: !!tc.info.done
                tone: boxTip.hovered ? "ink" : "inkMuted"
                seedKey: "card.box"
                TapHandler { onTapped: tc.toggleDone() }
                TipHover { id: boxTip; tip: tc.info.done ? "Desmarcar como concluída" : "Marcar como concluída" }
            }
            InkGlyph {
                visible: tc.locked
                glyph: "dot"
                width: theme.google.dotSize; height: theme.google.dotSize
                x: 7
                y: body.pitch - theme.card.baselineInset - height
                customColor: tc.info.color || theme.google.dotFallback
                seedKey: "card.dot"
            }
            Item {
                x: body.textX
                width: body.width - x
                height: body.titleRows * body.pitch
                Field {
                    id: titleEdit
                    objectName: "cardTitle"
                    color: tc.info.done ? theme.palette.inkMuted : theme.palette.ink
                    font.strikeout: !!tc.info.done
                    onCommitRequested: tc.commitTitle()
                    Keys.onReturnPressed: blank.forceActiveFocus()
                    Keys.onEnterPressed: blank.forceActiveFocus()
                    nextField: placeEdit
                }
            }
            FieldLabel {
                text: "local"
                line: body.titleRows
                visible: !tc.locked || placeEdit.text !== ""
            }
            Item {
                x: body.textX
                y: body.titleRows * body.pitch
                width: body.width - x
                height: body.placeRows * body.pitch
                clip: placeEdit.lineCount > body.placeRows
                Field {
                    id: placeEdit
                    objectName: "cardPlace"
                    maxLength: 300
                    hint: "onde vai ser?"
                    onCommitRequested: tc.commitPlace()
                    Keys.onReturnPressed: blank.forceActiveFocus()
                    Keys.onEnterPressed: blank.forceActiveFocus()
                    nextField: detailsEdit
                    prevField: titleEdit
                }
            }
            FieldLabel {
                text: "detalhes"
                line: body.detailRow
                visible: !tc.locked || detailsEdit.text !== ""
            }
            // os detalhes ocupam o resto do papel e rolam, de linha em linha
            Item {
                id: detailsView
                x: body.textX
                y: body.detailRow * body.pitch
                width: body.width - x
                height: Math.max(1, body.rows - body.detailRow) * body.pitch
                clip: true
                property real scrollY: 0
                readonly property int more: Math.max(0, detailsEdit.lineCount - Math.round(height / body.pitch))
                function scrollTo(y) {
                    scrollY = Math.max(0, Math.min(more, Math.round(y / body.pitch))) * body.pitch
                }
                onMoreChanged: scrollTo(scrollY)
                MouseArea {                // o papel vazio embaixo do texto também é o campo
                    anchors.fill: parent
                    enabled: !tc.locked
                    cursorShape: Qt.IBeamCursor
                    onPressed: { detailsEdit.forceActiveFocus(); detailsEdit.cursorPosition = detailsEdit.length }
                }
                Item {
                    y: -detailsView.scrollY
                    width: parent.width
                    Field {
                        id: detailsEdit
                        objectName: "cardDetails"
                        maxLength: 8000
                        hint: "anotações, o que levar, links…"
                        onCommitRequested: tc.commitDetails()
                        prevField: placeEdit
                        onCursorRectangleChanged: {
                            if (!activeFocus) return
                            var top = cursorRectangle.y
                            if (top < detailsView.scrollY) detailsView.scrollTo(top)
                            else if (top + body.pitch > detailsView.scrollY + detailsView.height + 1)
                                detailsView.scrollTo(top + body.pitch - detailsView.height)
                        }
                        onLoadedChanged: if (!activeFocus) detailsView.scrollTo(0)
                    }
                }
                WheelHandler {
                    target: null
                    enabled: detailsView.more > 0
                    onWheel: (ev) => {
                        tc.touch()
                        detailsView.scrollTo(detailsView.scrollY - Math.sign(ev.angleDelta.y) * 2 * body.pitch)
                    }
                }
            }
            Rectangle {                    // tem mais texto: barra fina, como a da pauta
                visible: detailsView.more > 0
                width: theme.folder.scrollWidth
                radius: width / 2
                x: body.width + 4
                readonly property real part: detailsView.height / (detailsView.height + detailsView.more * body.pitch)
                height: Math.max(16, detailsView.height * part)
                y: detailsView.y + (detailsView.height - height)
                   * (detailsView.more > 0 ? detailsView.scrollY / (detailsView.more * body.pitch) : 0)
                color: theme.palette.inkFaint
            }
        }

        // ---- o que se faz com ela
        Item {
            id: tools
            x: theme.card.padX - 6
            y: note.height - theme.card.toolBottom - height
            width: note.width - 2 * x
            height: theme.card.toolH
            Row {
                visible: !tc.locked
                spacing: theme.card.toolSpacing
                Tool {
                    objectName: "cardStar"
                    label: tc.info.important ? "destacada" : "destacar"
                    on: !!tc.info.important
                    tip: tc.info.important ? "Tirar o destaque" : "Destacar esta tarefa"
                    onClicked: tc.toggleImportant()
                    InkStar {
                        anchors.fill: parent
                        active: !!tc.info.important
                        hot: parent.parent.hot
                        seedKey: "card.tool.star"
                    }
                }
                Tool {
                    objectName: "cardRepeat"
                    label: tc.recurring ? "repete" : "repetir"
                    on: tc.recurring
                    tip: tc.recurring ? "Mudar a repetição" : "Repetir esta tarefa"
                    onClicked: { var id = tc.itemId; Qt.callLater(function() { tc.repeatRequested(agenda.resolveId(id)) }) }
                    InkGlyph {
                        anchors.fill: parent
                        glyph: "repeat"
                        tone: tc.recurring || parent.parent.hot ? "ink" : "inkMuted"
                        seedKey: "card.tool.repeat"
                    }
                }
            }
            Tool {                         // longe das outras, e pergunta antes
                id: eraseTool
                objectName: "cardErase"
                visible: !tc.locked
                anchors.right: parent.right
                label: "apagar"
                danger: true
                tip: "Apagar esta tarefa"
                onClicked: {
                    var i = tc.info
                    Qt.callLater(function() { eraseAsk.ask(eraseTool, agenda.resolveId(i.itemId), i.title, i.recurring) })
                }
                InkGlyph {
                    anchors.fill: parent
                    glyph: "eraser"
                    tone: parent.parent.hot ? "accent" : "inkMuted"
                    seedKey: "card.tool.eraser"
                }
            }
            Text {
                textFormat: Text.PlainText
                objectName: "cardSource"
                visible: tc.locked
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                anchors.bottom: parent.bottom
                wrapMode: Text.Wrap
                maximumLineCount: 2
                elide: Text.ElideRight
                text: "Google Agenda" + (tc.info.calendar ? " · " + tc.info.calendar : "") + "\nsó leitura: para mudar, use o Google"
                font.family: theme.fonts.body
                font.pixelSize: theme.google.infoSize
                color: theme.palette.inkMuted
            }
        }

        SheetVeil {
            x: -28; y: -28
            width: note.width + 56; height: note.height + 56
            bleed: 28
            seedKey: "note.card"
            opacity: tc.veil
            visible: tc.veil > 0
        }
    }

    function toggleDone() {
        var v = !info.done
        later(function(id) { agenda.setDone(id, v) })
    }
    function toggleImportant() {
        var v = !info.important, sc = scope
        later(function(id) { agenda.setImportant(id, v, sc) })
    }
}
