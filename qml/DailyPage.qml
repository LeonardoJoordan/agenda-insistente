import QtQuick
import PaperKit

// Folha principal: cabeçalho, frase do dia e a faixa do dia (preferência, padrão
// 06–24) com agenda.linesPerHour linhas por hora. A engrenagem troca o conteúdo
// pelas preferências.
// Altura da linha (1.1.0, pedido do usuário): quem manda é o tamanho da letra
// (preferência fontSize; theme.layout.linePitch acompanha). Faixa curta: as linhas
// esticam até o fim da folha, como antes. Faixa que não cabe: a pauta rola dentro da
// folha (scrollY), e ao aparecer a hora atual fica a 25% do topo do que se vê.
Item {
    id: page
    readonly property var maskMargins: ({ l: 46, t: 14, r: 28, b: 30 })
    readonly property real firstLineY: theme.layout.firstLineY
    readonly property real linesBottom: theme.layout.linesBottom    // a folha mostra a pauta até aqui
    readonly property int lineCount: agenda.lineCount
    readonly property real room: linesBottom - firstLineY            // altura visível da pauta
    readonly property real pitch: Math.max(theme.layout.linePitch, room / lineCount)
    // A rolagem para em linha inteira (o topo nunca mostra meia linha cortada): o fim
    // é arredondado para cima, e embaixo da última linha pode sobrar papel em branco.
    readonly property real maxScroll: {
        var over = lineCount * pitch - room
        return over > 0.5 ? Math.ceil(over / pitch - 0.01) * pitch : 0
    }
    property real scrollY: 0                                         // 0 = 1ª linha no topo
    // mudou a letra, a faixa ou as linhas por hora nas preferências: volta para a hora atual
    onMaxScrollChanged: if (settingsOpen) scrollToNow(); else scrollTo(scrollY)
    function scrollTo(y) { scrollY = Math.max(0, Math.min(maxScroll, y)) }
    function toLine(y) { return Math.round(y / pitch) * pitch }
    // mostra o trecho [top, bottom] da pauta (0 = 1ª linha), rolando o mínimo
    function ensureVisible(top, bottom) {
        if (top < scrollY) scrollTo(Math.floor(top / pitch + 0.01) * pitch)
        else if (bottom > scrollY + room)
            scrollTo(Math.min(Math.floor(top / pitch + 0.01), Math.ceil((bottom - room) / pitch - 0.01)) * pitch)
    }
    // a hora atual a 25% do topo (theme.now.fromTop): 75% do que se vê é o que ainda vem.
    // No começo e no fim do dia a pauta não tem para onde rolar, e ela fica onde der.
    function scrollToNow() {
        var y = minuteY(clockMinutes()) - firstLineY
        scrollTo(toLine(y - room * theme.now.fromTop))
    }
    // ---- a linha da hora atual (2026-12-16, pedido do usuário): anda com o relógio, por baixo
    // da pauta. Ela acorda só quando há um pixel novo a mostrar: a escala, a altura da linha e
    // as linhas por hora dizem quanto tempo um pixel da tela leva (na tela padrão, 90 s; com
    // tudo no máximo, uns 15 s), e o passo é sempre de 1 pixel, sem pulo nem trabalho à toa.
    // Parada quando não aparece: outro dia, preferências, janela escondida ou minimizada.
    property real fakeMinute: -1           // fotos e testes: fingir a hora
    function clockMinutes() {
        if (fakeMinute >= 0) return fakeMinute
        var d = new Date()
        return d.getHours() * 60 + d.getMinutes() + d.getSeconds() / 60
    }
    property real nowMinute: clockMinutes()
    function tickNow() { nowMinute = clockMinutes() }
    readonly property real pxPerMinute: pitch / agenda.minutesPerLine * shell.scale * Screen.devicePixelRatio
    readonly property bool nowShown: agenda.isToday && nowMinute >= agenda.viewStart && nowMinute <= agenda.viewEnd
    Timer {
        id: nowTimer
        objectName: "nowTimer"
        // no máximo 1 min: se o relógio mudar ou o computador acordar, ela se acerta logo
        interval: Math.max(theme.now.minMs, Math.min(theme.now.maxMs, 60000 / page.pxPerMinute))
        running: agenda.isToday && page.onScreen && !page.settingsOpen
        repeat: true
        triggeredOnStart: true
        onTriggered: page.tickNow()
    }
    readonly property bool onScreen: Window.visibility !== Window.Hidden
                                     && Window.visibility !== Window.Minimized
    // Abrir a janela (estava escondida ou minimizada) mostra sempre o agora: volta para hoje e
    // rola até a hora atual (2026-12-16, pedido do usuário). Só não troca de dia com um texto
    // pela metade, que seria gravado no dia errado.
    onOnScreenChanged: if (onScreen) Qt.callLater(arrive)
    function arrive() {
        var f = page.Window.window ? page.Window.window.activeFocusItem : null
        var typing = taskCard.typing || (!!f && f.cursorPosition !== undefined)
        if (!agenda.isToday && !typing) agenda.goToday()
        tickNow()
        scrollToNow()
    }
    Connections { target: shell; function onAppeared() { page.tickNow(); page.scrollToNow() } }
    // ↑/↓ e Tab levam a pauta junto: a linha (ou o bloco) em edição fica à vista
    function revealFocus() {
        var w = page.Window.window
        var hit = null
        for (var f = w ? w.activeFocusItem : null; f; f = f.parent) {
            if (!hit && f.lineInHour !== undefined && f.index !== undefined)        // uma TaskLine
                hit = { top: f.index * pitch, h: pitch }
            else if (!hit && f.block !== undefined)                                // um BlockCard
                hit = { top: f.y - firstLineY, h: Math.min(f.height, room) }
            if (f === scroller) {
                if (hit) ensureVisible(hit.top, hit.top + hit.h)
                return
            }
        }
    }
    // "anotar agora" da cutucada: hoje, a hora atual à vista e o cursor na linha dela
    function writeNow() {
        settingsOpen = false
        if (!agenda.isToday) agenda.goToday()
        scrollToNow()
        var d = new Date()
        var i = Math.floor((d.getHours() * 60 + d.getMinutes() - agenda.viewStart) / agenda.minutesPerLine)
        i = Math.max(0, Math.min(lineCount - 1, i))
        Qt.callLater(function() {
            var it = lines.itemAt(i)
            if (!it) return
            if (it.freeCol >= 0) it.focusBlank()
            else it.focusEditor(0)
        })
    }
    // y do minuto m (minutos desde as 00:00) na folha (no conteúdo que rola)
    function minuteY(m) { return firstLineY + (m - agenda.viewStart) * pitch / agenda.minutesPerLine }
    // um ponto de outro item, na altura da pauta (conta a rolagem): TaskDrag
    function pautaYOf(item, x, y) { return scroller.mapFromItem(item, x, y).y }
    readonly property real linesX: 44
    readonly property real taskX: 56
    // área dos blocos: a caixa do bloco alinha com a caixa das linhas
    readonly property real blockX: taskX + theme.layout.hourColumn - theme.layout.blockPad
    readonly property real blockFullW: width - 34 - blockX
    // Eventos de dia inteiro (Google) viram post-its no cabeçalho (AllDayStickers): a
    // página fica inteira para as tarefas; a frase do dia estreita entre os post-its.
    readonly property bool hasAllDay: agenda.allDay.length > 0
    readonly property real areaW: blockFullW
    readonly property real quoteW: hasAllDay ? theme.layout.stickerQuoteW : width - 2 * taskX
    // coluna c de n: tudo o que acontece no mesmo horário divide a largura (até 4)
    function colX(c, n) { return blockX + c * (areaW + theme.layout.blockGap) / n }
    function colW(n) { return (areaW - (n - 1) * theme.layout.blockGap) / n }
    property bool settingsOpen: false
    property real veil: 0          // 0–1: véu branco por cima (post-it aberto)
    signal cardRequested(string itemId)    // clicou numa tarefa ou evento: abrir a ficha
    signal menuRequested(string itemId, var item, real x, real y)      // botão direito
    signal timeEditRequested(string itemId, var anchor, string scope)   // clique no horário de uma tarefa
    signal pendingRequested()                             // marcador vermelho: abrir as pendentes
    readonly property alias flag: flag

    // Tarefa selecionada (um clique): cantinhos à caneta, a ficha (TaskCard) e o teclado agindo
    // sobre ela (Enter edita, Delete pergunta se apaga, Ctrl+D, Ctrl+I, Esc solta). Dois
    // cliques editam. Só o id fica guardado: gravar recria os delegados.
    property string selectedId: ""
    property bool interactive: true        // sem post-it, pergunta ou arrasto por cima (Main.qml)
    property var resizing: null            // linha ou bloco sendo esticado pela borda
    function selectTask(id) {
        agendaContent.forceActiveFocus()       // um campo em edição grava antes
        selectedId = id
        cardRequested(id)
    }
    function menuFor(id, item, x, y) { selectTask(id); menuRequested(id, item, x, y) }
    function selectedTask() { return taskOf(selectedId) }
    // o clique (coordenadas da janela) caiu nesta tarefa?
    function onTask(id, x, y) {
        var it = taskOf(id)
        return !!it && it.contains(it.mapFromItem(null, x, y))
    }
    function taskOf(id) {
        if (!id) return null
        for (var i = 0; i < blockRep.count; i++) {
            var b = blockRep.itemAt(i)
            if (b && b.block.itemId === id) return b
        }
        for (var j = 0; j < lines.count; j++) {
            var l = lines.itemAt(j), e = l ? l.entryFor(id) : null
            if (e) return e
        }
        return null
    }
    function actSelected(what) { var it = selectedTask(); if (it) it.act(what) }
    Connections {
        target: agenda
        // um dia de série muda de id ao ser gravado; apagada ou em outro dia, solta
        function onDayChanged() {
            if (!page.selectedId) return
            page.selectedId = agenda.resolveId(page.selectedId)
            if (!page.selectedTask()) page.selectedId = ""
        }
    }
    readonly property bool keysOnTask: selectedId !== "" && interactive && !settingsOpen
                                      && !taskCard.typing
    Shortcut { sequences: ["Return", "Enter", "F2"]; enabled: page.keysOnTask; onActivated: page.actSelected("edit") }
    Shortcut { sequences: ["Delete", "Ctrl+Delete"]; enabled: page.keysOnTask; onActivated: page.actSelected("erase") }
    Shortcut { sequence: "Ctrl+D"; enabled: page.keysOnTask; onActivated: page.actSelected("done") }
    Shortcut { sequence: "Ctrl+I"; enabled: page.keysOnTask; onActivated: page.actSelected("important") }
    Shortcut { sequence: "Esc"; enabled: page.keysOnTask && !taskCard.shown; onActivated: page.selectedId = "" }

    // Bloco aberto pelo "+": linhas [openFirst, openLast] liberadas à esquerda.
    // Clicar fora dessas linhas (ou levar o cursor para outra) recolhe o bloco.
    property string openBlockId: ""
    property int openFirst: -1
    property int openLast: -1
    // Linha aberta pelo "+" na frente da tarefa (uma coluna vazia a mais): mesma regra
    property int openLine: -1
    readonly property string shownDate: agenda.selectedDate
    onShownDateChanged: { openBlockId = ""; openLine = -1; taskCard.close() }   // o controller já esquece
    function closeOpenBlock() {
        var ag = agenda
        if (openLine >= 0) {
            openLine = -1
            Qt.callLater(function() { ag.setOpenLine(-1) })
        }
        if (!openBlockId) return
        var id = openBlockId
        openBlockId = ""
        Qt.callLater(function() { ag.setSplit(id, false) })
    }
    function openLineAt(i) {
        if (openBlockId) closeOpenBlock()
        var ag = agenda, rows = lines
        openLine = i
        openFirst = i; openLast = i
        Qt.callLater(function() {
            ag.setOpenLine(i)
            var it = rows.itemAt(i); if (it) it.focusBlank()
        })
    }
    Connections {
        target: shell
        function onWindowPressed(x, y) {
            // clicar fora solta a seleção (a ficha não é "fora")
            if (page.selectedId && page.interactive && !taskCard.hit(x, y)
                    && !page.onTask(page.selectedId, x, y)) page.selectedId = ""
            if (!page.openBlockId && page.openLine < 0) return
            var q = scroller.mapFromItem(null, x, y)         // coordenadas da pauta que rola
            var top = page.firstLineY + page.openFirst * page.pitch
            var bottom = page.firstLineY + (page.openLast + 1) * page.pitch
            if (q.x < 0 || q.x > page.width || q.y < top || q.y > bottom)
                page.closeOpenBlock()
        }
    }
    Connections {
        target: page.Window.window
        function onActiveFocusItemChanged() {
            page.revealFocus()
            if (page.selectedId)                              // um campo da pauta em edição
                for (var g = page.Window.window.activeFocusItem; g; g = g.parent)
                    if (g.lineInHour !== undefined || g.block !== undefined) { page.selectedId = ""; break }
            if (!page.openBlockId && page.openLine < 0) return
            for (var f = page.Window.window.activeFocusItem; f; f = f.parent) {
                if (f.lineInHour !== undefined && f.index !== undefined) {     // uma TaskLine
                    if (f.index < page.openFirst || f.index > page.openLast) page.closeOpenBlock()
                    return
                }
                if (f.block !== undefined) {                                   // um BlockCard
                    if (page.openLine >= 0 || f.block.itemId !== page.openBlockId) page.closeOpenBlock()
                    return
                }
            }
        }
    }

    PaperSheet {
        x: -30; y: -30
        width: page.width + 60; height: page.height + 60
        bleed: 30; stack: 2
        seedKey: "agenda.sheet"
    }
    SheetGrip { anchors.fill: parent }

    WindowControls {
        anchors.right: parent.right
        anchors.rightMargin: 12
        y: 10
    }

    // Engrenagem: vira a folha para as preferências (e volta).
    InkGlyph {
        id: gear
        glyph: "gear"
        x: 34; y: 10
        width: 30; height: 30
        seedKey: "ctl.gear"
        tone: gearHover.hovered || page.settingsOpen ? "ink" : "inkMuted"
        opacity: gearHover.hovered || page.settingsOpen ? 1.0 : 0.55
        TipHover { id: gearHover; tip: page.settingsOpen ? "Voltar para a agenda" : "Preferências" }
        TapHandler { onTapped: { settingsPage.pickerOpen = false
                                 page.settingsOpen = !page.settingsOpen } }
    }
    Shortcut {
        sequence: "Esc"
        enabled: page.settingsOpen
        onActivated: settingsPage.pickerOpen ? settingsPage.pickerOpen = false : page.settingsOpen = false
    }

    Item {
        id: agendaContent
        anchors.fill: parent
        visible: !page.settingsOpen

        // Nome e data ocupam áreas fixas, sem deslocar as setas ao mudar o dia.
        PageHeader {
            id: header
            dividerSeed: "agenda.divider." + agenda.selectedDate
            Item {
                id: dateBox
                anchors.right: parent.right
                width: header.style.dateWidth
                height: parent.height
                Row {
                    anchors.horizontalCenter: parent.horizontalCenter
                    spacing: header.style.dateGap
                    Text {
                        textFormat: Text.PlainText
                        text: agenda.dayNumber
                        anchors.baseline: parent.top
                        anchors.baselineOffset: header.style.dayBaseline
                        font.family: theme.fonts.title
                        font.pixelSize: header.style.daySize
                        color: theme.palette.accent
                    }
                    Item {
                        width: Math.max(weekday.implicitWidth, month.implicitWidth)
                        height: dateBox.height
                        Text {
                            textFormat: Text.PlainText
                            id: weekday
                            text: agenda.weekdayLabel
                            anchors.baseline: parent.top
                            anchors.baselineOffset: header.style.weekdayBaseline
                            font.family: theme.fonts.display
                            font.bold: true
                            font.pixelSize: header.style.weekdaySize
                            color: theme.palette.ink
                        }
                        Text {
                            textFormat: Text.PlainText
                            id: month
                            text: agenda.dayMonthLabel + " de " + agenda.yearLabel
                            anchors.baseline: parent.top
                            anchors.baselineOffset: header.style.monthBaseline
                            font.family: theme.fonts.body
                            font.pixelSize: header.style.monthSize
                            color: theme.palette.inkMuted
                        }
                    }
                }
                InkArrow {
                    direction: -1
                    width: header.style.arrowW; height: header.style.arrowH
                    anchors.left: parent.left
                    anchors.verticalCenter: parent.verticalCenter
                    seedKey: "agenda.prev"
                    TapHandler { onTapped: agenda.shiftDay(-1) }
                    TipHover { tip: "Dia anterior" }
                }
                InkArrow {
                    direction: 1
                    width: header.style.arrowW; height: header.style.arrowH
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    seedKey: "agenda.next"
                    TapHandler { onTapped: agenda.shiftDay(1) }
                    TipHover { tip: "Próximo dia" }
                }
            }
        }

        // Frase do dia (data/frases.json), no lugar da antiga linha de prioridade.
        // Entre post-its, mais estreita: quebra em até 2 linhas, e a última fica no lugar.
        // Com post-its só à direita (1 evento), ocupa também a sobra da esquerda.
        FontMetrics { id: quoteMetrics; font: quoteText.font }
        Text {
            textFormat: Text.PlainText
            id: quoteText
            readonly property bool rightOnly: page.hasAllDay && stickers.nLeft === 0
            x: rightOnly ? page.linesX : (parent.width - width) / 2
            width: rightOnly ? stickers.rightX - theme.sticker.gap - page.linesX : page.quoteW
            anchors.baseline: parent.top
            anchors.baselineOffset: page.firstLineY - 4 - theme.layout.quoteGap
                                    - (lineCount - 1) * quoteMetrics.height
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            maximumLineCount: 2
            elide: Text.ElideRight
            text: agenda.dailyQuote
            font.family: theme.fonts.body           // discreta, como o antigo rótulo "Prioridade:"
            font.pixelSize: theme.layout.quoteSize
            color: theme.palette.inkMuted
        }

        // A pauta (linhas, horas e blocos) rola dentro desta janela; o resto da folha
        // fica parado. Dentro de `scroller` valem as coordenadas da própria página
        // (firstLineY + i × pitch), deslocadas por scrollY.
        Item {
            id: pautaView
            objectName: "pautaView"
            y: page.firstLineY - 4
            width: page.width
            height: page.room + 8
            clip: true

            WheelHandler {
                target: null
                enabled: page.maxScroll > 0
                onWheel: (ev) => {
                    if (ev.pixelDelta.y !== 0)                    // touchpad: contínuo
                        page.scrollTo(page.scrollY - ev.pixelDelta.y)
                    else                                          // roda: 3 linhas por "clique"
                        page.scrollTo(page.toLine(page.scrollY - ev.angleDelta.y / 120 * page.pitch * 3))
                }
            }

            Item {
                id: scroller
                y: -pautaView.y - page.scrollY
                width: page.width
                height: page.height + page.maxScroll

                NowStroke {
                    objectName: "nowStroke"
                    visible: page.nowShown
                    x: page.linesX - 4
                    width: page.width - page.linesX - 24
                    height: theme.now.height
                    // em pixels inteiros da tela: o traço não fica borrado entre dois
                    readonly property real unit: 1 / (shell.scale * Screen.devicePixelRatio)
                    y: Math.round((page.minuteY(page.nowMinute) - height / 2) / unit) * unit
                    seedKey: "agenda.now"
                }

                RuledLines {
                    x: page.linesX
                    y: page.firstLineY - 4
                    width: page.width - page.linesX - 30
                    height: page.lineCount * page.pitch + 8
                    count: page.lineCount
                    pitch: page.pitch
                    majorEvery: agenda.linesPerHour
                    minorInset: page.taskX + theme.layout.hourColumn - page.linesX - 6
                    seedKey: "agenda.rules." + agenda.selectedDate   // traço muda com o dia
                }

                Repeater {
                    id: lines
                    model: agenda.slots
                    delegate: TaskLine {
                        x: page.taskX
                        y: page.firstLineY + index * page.pitch
                        width: page.width - page.taskX - 34
                        height: page.pitch
                        areaX: page.blockX - page.taskX
                        areaW: page.areaW
                        onTimeEditRequested: (id, anchor, sc) => page.timeEditRequested(id, anchor, sc)
                        onAddRequested: page.openLineAt(index)
                        onMoveFocus: (d, col) => {
                            // pula as linhas que estão sob blocos
                            var j = index + d
                            while (lines.itemAt(j) && lines.itemAt(j).covered) j += d
                            var it = lines.itemAt(j)
                            if (it) it.focusEditor(col)
                        }
                    }
                }

                // Eventos longos, pelo minuto exato: 07:15 começa no meio da linha das 07:00.
                // Lado a lado só quando os horários se cruzam: colunas iguais, até 4.
                Repeater {
                    id: blockRep
                    model: agenda.blocks
                    delegate: BlockCard {
                        required property var modelData
                        block: modelData
                        x: page.colX(modelData.column, modelData.ncols)
                        width: page.colW(modelData.ncols)
                        originY: page.minuteY(0)
                        pxPerMin: page.pitch / agenda.minutesPerLine
                        onTimeClicked: (anchor, sc) => page.timeEditRequested(modelData.itemId, anchor, sc)
                        onSplitRequested: {
                            // o bloco vai para a direita e o cursor entra na 1ª linha liberada;
                            // este delegado é recriado: guarda as referências antes
                            var id = modelData.itemId, ag = agenda, rows = lines
                            page.openLine = -1             // uma coisa aberta de cada vez
                            var v0 = agenda.viewStart, mpl = agenda.minutesPerLine
                            var first = Math.floor((modelData.start - v0) / mpl)
                            page.openFirst = first
                            page.openLast = Math.ceil((modelData.end - v0) / mpl) - 1
                            page.openBlockId = id
                            Qt.callLater(function() {
                                ag.setOpenLine(-1)
                                ag.setSplit(id, true)
                                var it = rows.itemAt(first); if (it) it.focusEditor(0)
                            })
                        }
                    }
                }
            }   // scroller
        }       // pautaView

        // Eventos de dia inteiro: post-its de cada lado da frase do dia (por cima das
        // linhas; ficam parados quando a pauta rola)
        AllDayStickers {
            id: stickers
            objectName: "allDayStickers"
            z: 5
            visible: page.hasAllDay
            width: page.width; height: page.firstLineY
            readonly property real gap: theme.sticker.gap
            leftX: page.linesX
            leftW: page.width / 2 - page.quoteW / 2 - gap - page.linesX
            rightX: page.width / 2 + page.quoteW / 2 + gap
            rightW: page.width - 34 - rightX
            bottomY: page.firstLineY + theme.sticker.overlap
            day: agenda.selectedDate
            veil: page.veil * theme.zoom.veilOpacity
            onOpen: (id) => page.cardRequested(id)
        }

        // Barra de rolagem da pauta, na margem direita (só quando a faixa não cabe):
        // traço fino como o das preferências; arrastar ou clicar no trilho rola.
        Item {
            id: scrollBar
            objectName: "pautaScrollBar"
            visible: page.maxScroll > 0
            x: page.width - 27
            y: page.firstLineY
            width: 14
            height: page.room
            readonly property real thumbH: Math.max(28, height * page.room / (page.room + page.maxScroll))
            readonly property real travel: height - thumbH
            readonly property real thumbY: page.maxScroll > 0 ? travel * page.scrollY / page.maxScroll : 0
            Rectangle {
                x: (parent.width - width) / 2
                y: scrollBar.thumbY
                width: theme.folder.scrollWidth * (barArea.containsMouse || barArea.pressed ? 1.6 : 1)
                height: scrollBar.thumbH
                radius: width / 2
                color: barArea.containsMouse || barArea.pressed ? theme.palette.inkMuted : theme.palette.inkFaint
            }
            MouseArea {
                id: barArea
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                property real grab: 0
                function follow(my) {
                    if (scrollBar.travel > 0)
                        page.scrollTo((my - grab) / scrollBar.travel * page.maxScroll)
                }
                onPressed: (mouse) => {
                    var onThumb = mouse.y >= scrollBar.thumbY && mouse.y <= scrollBar.thumbY + scrollBar.thumbH
                    grab = onThumb ? mouse.y - scrollBar.thumbY : scrollBar.thumbH / 2
                    follow(mouse.y)
                }
                onPositionChanged: (mouse) => { if (pressed) follow(mouse.y) }
                onReleased: page.scrollTo(page.toLine(page.scrollY))     // solta em linha inteira
            }
        }
    }

    SettingsPage {
        id: settingsPage
        objectName: "settingsPage"
        anchors.fill: parent
        visible: page.settingsOpen
        onCloseRequested: page.settingsOpen = false
    }

    // véu: mesma geometria da PaperSheet acima, por cima de todo o conteúdo
    SheetVeil {
        x: -30; y: -30
        width: page.width + 60; height: page.height + 60
        bleed: 30; stack: 2
        seedKey: "agenda.sheet"
        opacity: page.veil
        visible: page.veil > 0
    }

    // Marcador adesivo vermelho saindo pela borda de cima: só existe com pendências
    // (tarefas não concluídas de dias anteriores). Clicar abre o post-it delas.
    // A cada shiverEveryMs ele treme "de frio" e cresce um pouco, para incomodar
    // (pedido do usuário). Pausa com o mouse em cima, com post-it aberto (véu) e
    // com a janela escondida. O tremor fica num item interno: o externo, parado,
    // é o que entra na máscara, com margem para o tamanho máximo.
    Item {
        id: flag
        objectName: "pendingFlag"
        readonly property var maskMargins: ({ l: 13, t: 10, r: 13, b: 10 })
        visible: agenda.pendingCount > 0 && !page.settingsOpen
        onVisibleChanged: page.flagVisibleChanged()
        x: 84; y: -22                          // com o crescimento, a ponta ainda cabe na janela
        width: 122; height: 50

        readonly property bool canShiver: visible && page.veil === 0 && !flagHover.hovered
                                          && page.Window.visibility !== Window.Hidden
                                          && page.Window.visibility !== Window.Minimized
        onCanShiverChanged: if (!canShiver) { shiverAnim.stop(); shaker.scale = 1; shaker.rotation = 0 }
        Timer {
            id: shiverTimer
            objectName: "flagShiverTimer"
            interval: theme.pending.shiverEveryMs
            repeat: true
            running: flag.canShiver
            onTriggered: shiverAnim.restart()
        }

        Item {
            id: shaker
            objectName: "flagShaker"
            width: parent.width; height: parent.height
            y: flagHover.hovered ? -2 : 0          // levanta um pouco com o mouse em cima
            transformOrigin: Item.Center

            // Tremor em duas rajadas: uma forte (shiverFirstMs), uma pausa curta
            // (shiverPauseMs) e uma mais fraca (shiverSecondMs) que desacelera e
            // termina suave. A escala bate junto, como um coração: cresce em cada
            // rajada e volta ao normal entre elas e no fim.
            ParallelAnimation {
                id: shiverAnim
                readonly property real amp: theme.pending.shiverAngle
                readonly property real b1: theme.pending.shiverFirstMs / 6      // meio vaivém da 1ª rajada
                readonly property real t2: theme.pending.shiverSecondMs
                // escala em duas batidas, como um coração ("tum-tum"): sobe rápido,
                // desce devagar; a 2ª é um pouco mais fraca e termina suave
                SequentialAnimation {
                    NumberAnimation { target: shaker; property: "scale"; to: theme.pending.shiverScale
                                      duration: 80; easing.type: Easing.OutQuad }
                    PauseAnimation { duration: theme.pending.shiverFirstMs - 180 }
                    NumberAnimation { target: shaker; property: "scale"; to: 1
                                      duration: 100 + theme.pending.shiverPauseMs; easing.type: Easing.InOutSine }
                    NumberAnimation { target: shaker; property: "scale"; to: theme.pending.shiverScale2
                                      duration: 80; easing.type: Easing.OutQuad }
                    PauseAnimation { duration: Math.max(0, shiverAnim.t2 - 260) }
                    NumberAnimation { target: shaker; property: "scale"; to: 1
                                      duration: 180; easing.type: Easing.InOutSine }
                }
                SequentialAnimation {
                    // 1ª rajada: forte e regular
                    NumberAnimation { target: shaker; property: "rotation"; to: -shiverAnim.amp; duration: shiverAnim.b1 / 2; easing.type: Easing.InOutSine }
                    NumberAnimation { target: shaker; property: "rotation"; to: shiverAnim.amp; duration: shiverAnim.b1; easing.type: Easing.InOutSine }
                    NumberAnimation { target: shaker; property: "rotation"; to: -shiverAnim.amp; duration: shiverAnim.b1; easing.type: Easing.InOutSine }
                    NumberAnimation { target: shaker; property: "rotation"; to: shiverAnim.amp; duration: shiverAnim.b1; easing.type: Easing.InOutSine }
                    NumberAnimation { target: shaker; property: "rotation"; to: -shiverAnim.amp; duration: shiverAnim.b1; easing.type: Easing.InOutSine }
                    NumberAnimation { target: shaker; property: "rotation"; to: shiverAnim.amp; duration: shiverAnim.b1; easing.type: Easing.InOutSine }
                    NumberAnimation { target: shaker; property: "rotation"; to: 0; duration: shiverAnim.b1 / 2; easing.type: Easing.InOutSine }
                    PauseAnimation { duration: theme.pending.shiverPauseMs }
                    // 2ª rajada: mais fraca, cada vaivém menor e mais lento até parar
                    NumberAnimation { target: shaker; property: "rotation"; to: -shiverAnim.amp * 0.7; duration: shiverAnim.t2 * 0.13; easing.type: Easing.InOutSine }
                    NumberAnimation { target: shaker; property: "rotation"; to: shiverAnim.amp * 0.45; duration: shiverAnim.t2 * 0.18; easing.type: Easing.InOutSine }
                    NumberAnimation { target: shaker; property: "rotation"; to: -shiverAnim.amp * 0.25; duration: shiverAnim.t2 * 0.21; easing.type: Easing.InOutSine }
                    NumberAnimation { target: shaker; property: "rotation"; to: shiverAnim.amp * 0.1; duration: shiverAnim.t2 * 0.23; easing.type: Easing.InOutSine }
                    NumberAnimation { target: shaker; property: "rotation"; to: 0; duration: shiverAnim.t2 * 0.25; easing.type: Easing.OutSine }
                }
            }

            StickyFlag {
                width: parent.width; height: parent.height
                angle: -2.2
                veil: page.veil * theme.zoom.veilOpacity
                seedKey: "agenda.pendingFlag"
            }
            Text {
                textFormat: Text.PlainText
                anchors.horizontalCenter: parent.horizontalCenter
                y: 6
                rotation: -2.2
                text: agenda.pendingCount === 1 ? "1 pendente" : agenda.pendingCount + " pendentes"
                font.family: theme.fonts.display
                font.pixelSize: 16
                font.bold: true
                color: theme.pending.flagText
                opacity: 1 - page.veil * theme.zoom.veilOpacity
            }
        }
        TipHover { id: flagHover; tip: "Tarefas de dias anteriores que não foram concluídas" }
        TapHandler { onTapped: page.pendingRequested() }
    }
    signal flagVisibleChanged()

    SpiralBinding {
        veil: page.veil * theme.zoom.veilOpacity
        x: -40; y: 24
        width: 84; height: page.height - 48
        edgeX: 40; holeX: 58
        ringPitch: 36
        seedKey: "agenda.spiral"
    }
}
