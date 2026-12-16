import QtQuick
import PaperKit

// Preferências, escritas na própria folha da agenda (a engrenagem vira a página).
// Tudo grava na hora em `prefs` (QSettings); não há botão de salvar.
// Divididas em abas, como uma pasta de arquivo (2026-12-12, pedido do usuário):
// Aparência · Agenda · Lembretes · Sincronização · Sobre. Ctrl+Tab troca de aba.
Item {
    id: sp
    signal closeRequested()

    readonly property real textSize: theme.layout.settingsTextSize
    readonly property real hintSize: theme.layout.settingsHintSize
    readonly property bool nagOn: prefs.nagEnabled

    // ---- componentes de papel ------------------------------------------
    component FirstTitle: SettingsSection { topPadding: 0 }
    component Hint: Text {
        textFormat: Text.PlainText
        font.family: theme.fonts.body
        font.pixelSize: sp.hintSize
        color: theme.palette.inkMuted
        wrapMode: Text.WordWrap
    }
    component Label: Text {
        textFormat: Text.PlainText
        font.family: theme.fonts.body
        font.pixelSize: sp.textSize
        color: theme.palette.ink
    }

    // Opções lado a lado; a escolhida ganha um círculo à mão.
    component Choice: Row {
        id: ch
        property var options: []          // [{label, value}]
        property var current
        property string seedBase: ""
        signal picked(var value)
        spacing: 20
        Repeater {
            model: ch.options
            delegate: Item {
                required property var modelData
                required property int index
                readonly property bool on: modelData.value === ch.current
                width: optText.implicitWidth + 16
                height: optText.implicitHeight + 10
                HandCircle {
                    visible: parent.on
                    anchors.centerIn: parent
                    width: parent.width * 1.1 + 14; height: parent.height + 8
                    tone: "title"
                    seedKey: "pref." + ch.seedBase + "." + index
                }
                Text {
                    textFormat: Text.PlainText
                    id: optText
                    anchors.centerIn: parent
                    text: modelData.label
                    font.family: theme.fonts.body
                    font.pixelSize: sp.textSize
                    color: parent.on ? theme.palette.ink : theme.palette.inkMuted
                }
                TapHandler { onTapped: ch.picked(modelData.value) }
                HoverHandler { cursorShape: Qt.PointingHandCursor }
            }
        }
    }

    // Caixa de seleção + texto; clicar em qualquer parte alterna.
    component Toggle: Row {
        id: tg
        property bool checked: false
        property string text: ""
        property string seedKey: ""
        signal toggled()
        spacing: 8
        InkBox {
            width: 22; height: 22
            anchors.verticalCenter: parent.verticalCenter
            checked: tg.checked
            seedKey: tg.seedKey
        }
        Label { text: tg.text; anchors.verticalCenter: parent.verticalCenter }
        TapHandler { onTapped: tg.toggled() }
        HoverHandler { cursorShape: Qt.PointingHandCursor }
    }

    // ---- conteúdo ------------------------------------------------------
    readonly property real folderPad: 4        // PAD da FolderTabs (folga do traço)
    readonly property var tabNames: ["Aparência", "Agenda", "Lembretes", "Sincronização", "Sobre"]
    property int tab: 0                    // fica guardada enquanto o app está aberto
    property bool pickerOpen: false
    function openPicker() { appCatalog.refresh(); pickerOpen = true }
    function nextTab(d) { tab = (tab + d + tabNames.length) % tabNames.length }
    onTabChanged: { if (tab === 3) google.reload(); if (tab === 4) about.refresh() }
    onVisibleChanged: if (visible && tab === 3) google.reload()

    Shortcut {
        sequences: ["Ctrl+Tab", "Ctrl+PgDown"]
        enabled: sp.visible && !sp.pickerOpen
        onActivated: sp.nextTab(1)
    }
    Shortcut {
        sequences: ["Ctrl+Shift+Tab", "Ctrl+Backtab", "Ctrl+PgUp"]
        enabled: sp.visible && !sp.pickerOpen
        onActivated: sp.nextTab(-1)
    }

    Item {
        anchors.fill: parent
        visible: !sp.pickerOpen

        SettingsHeader {
            title: "PREFERÊNCIAS"
            backLabel: "Voltar à agenda"
            onBack: sp.closeRequested()
        }
        Hint {                                 // embaixo da pasta
            anchors.horizontalCenter: parent.horizontalCenter
            y: folder.y + folder.height + theme.folder.hintY
            text: "As alterações são salvas na hora. Pressione Esc para voltar à agenda."
        }

        FolderTabs {
            id: folder
            x: theme.folder.x
            y: theme.folder.y
            width: parent.width - x - theme.folder.rightInset
            height: parent.height - y - theme.folder.bottomInset
            current: sp.tab
            seedKey: "pref.folder"
            tabs: {
                var r = []
                for (var i = 0; i < tabRow.count; i++) {
                    var it = tabRepeater.itemAt(i)
                    if (it) r.push([theme.folder.firstTabX + it.x, it.width])
                }
                return r
            }

            Row {
                id: tabRow
                readonly property int count: tabRepeater.count
                x: sp.folderPad + theme.folder.firstTabX
                y: sp.folderPad
                spacing: theme.folder.tabGap
                Repeater {
                    id: tabRepeater
                    model: sp.tabNames
                    delegate: Item {
                        required property string modelData
                        required property int index
                        readonly property bool on: index === sp.tab
                        objectName: "prefTab." + index
                        // largura pelo negrito, para as abas não andarem ao trocar
                        TextMetrics {
                            id: tabMetrics
                            font.family: theme.fonts.display
                            font.pixelSize: theme.folder.labelSize
                            font.bold: true
                            text: modelData
                        }
                        width: Math.ceil(tabMetrics.advanceWidth) + 2 * theme.folder.tabPad
                        height: theme.folder.tabHeight
                        Text {
                            textFormat: Text.PlainText
                            id: tabText
                            anchors.centerIn: parent
                            anchors.verticalCenterOffset: 1
                            text: modelData
                            font.family: theme.fonts.display
                            font.pixelSize: theme.folder.labelSize
                            font.bold: parent.on
                            color: parent.on ? theme.palette.title
                                 : tabHover.hovered ? theme.palette.ink : theme.palette.inkMuted
                        }
                        InkStrike {
                            visible: parent.on
                            anchors.horizontalCenter: parent.horizontalCenter
                            anchors.bottom: parent.bottom
                            width: tabMetrics.advanceWidth
                            height: theme.layout.dailyHeader.flourishHeight
                            tone: "accent"
                            seedKey: "pref.tab." + index
                        }
                        TapHandler { onTapped: sp.tab = index }
                        HoverHandler { id: tabHover; cursorShape: Qt.PointingHandCursor }
                    }
                }
            }

            // corpo da pasta
            Item {
                id: content
                x: sp.folderPad + theme.folder.contentX
                y: sp.folderPad + theme.folder.tabHeight + theme.folder.contentY
                width: folder.width - 2 * x
                height: folder.height - y - sp.folderPad

                // ---------------- Aparência
                Column {
                    objectName: "prefAparencia"
                    visible: sp.tab === 0
                    width: parent.width
                    spacing: theme.folder.rowGap

                    // Tamanho (1.1.0, pedido do usuário): a escala saiu do menu da bandeja;
                    // a letra é nova. As linhas da agenda acompanham a letra.
                    FirstTitle { text: "Tamanho" }
                    Row {
                        spacing: 14
                        Label {
                            width: theme.folder.sizeLabelWidth
                            text: "Agenda na tela"
                            anchors.verticalCenter: parent.verticalCenter
                        }
                        NumberField {
                            objectName: "scale"
                            anchors.verticalCenter: parent.verticalCenter
                            value: Math.round(shell.scale * 100)
                            minValue: 50
                            maxValue: 180
                            stepSize: 5
                            suffix: " %"
                            fontSize: sp.textSize + 2
                            seedKey: "pref.scale"
                            onEdited: (v) => shell.scaleAround(v / 100)    // cresce em volta do mouse
                        }
                    }
                    Row {
                        spacing: 14
                        Label {
                            width: theme.folder.sizeLabelWidth
                            text: "Letra das tarefas"
                            anchors.verticalCenter: parent.verticalCenter
                        }
                        NumberField {
                            objectName: "fontSize"
                            anchors.verticalCenter: parent.verticalCenter
                            value: prefs.fontSize
                            minValue: 12
                            maxValue: 24
                            fontSize: sp.textSize + 2
                            seedKey: "pref.fontSize"
                            onEdited: (v) => prefs.fontSize = v
                        }
                    }
                    Hint {
                        width: parent.width
                        text: "\"Agenda na tela\" aumenta ou diminui tudo (também com Ctrl + e Ctrl −). "
                            + "\"Letra das tarefas\" muda só o texto, e as linhas acompanham: se o horário "
                            + "do dia não couber na folha, a agenda ganha uma barra de rolagem."
                    }

                    SettingsSection { text: "Cor do marca-texto" }
                    Hint {
                        width: parent.width
                        text: "Escolha como destacar as tarefas importantes na agenda."
                    }
                    Row {
                        width: parent.width
                        Repeater {
                            model: theme.markerChoices
                            delegate: Item {
                                required property var modelData
                                objectName: "prefColor." + modelData.name
                                readonly property bool on: prefs.markerColor.toLowerCase() === modelData.color.toLowerCase()
                                width: parent.width / theme.markerChoices.length
                                height: theme.folder.swatchHeight
                                InkMarker {
                                    anchors.centerIn: ring
                                    width: theme.folder.swatchWidth; height: theme.folder.swatchStroke
                                    customColor: modelData.color
                                    seedKey: "pref.swatch." + modelData.name
                                }
                                HandCircle {
                                    id: ring
                                    visible: parent.on
                                    anchors.horizontalCenter: parent.horizontalCenter
                                    width: theme.folder.swatchWidth + theme.folder.swatchPad
                                    height: theme.folder.swatchStroke + theme.folder.swatchPad
                                    tone: "title"
                                    seedKey: "pref.swatch.on." + modelData.name
                                }
                                Label {
                                    text: modelData.name
                                    anchors.horizontalCenter: parent.horizontalCenter
                                    anchors.bottom: parent.bottom
                                    color: parent.on ? theme.palette.title
                                         : swatchHover.hovered ? theme.palette.ink : theme.palette.inkMuted
                                }
                                TapHandler { onTapped: prefs.markerColor = modelData.color }
                                HoverHandler { id: swatchHover; cursorShape: Qt.PointingHandCursor }
                            }
                        }
                    }

                    SettingsSection { text: "Prévia na agenda" }
                    Item {
                        width: parent.width
                        height: preview.pitch * preview.count
                        RuledLines {
                            id: preview
                            y: -sp.folderPad
                            width: parent.width; height: parent.height + 2 * sp.folderPad
                            count: examples.count
                            pitch: theme.folder.previewPitch
                            seedKey: "pref.preview"
                        }
                        Repeater {
                            id: examples
                            model: [
                                { time: "09:00", title: "Organizar a semana" },
                                { time: "10:30", title: "Apresentar o projeto", important: true },
                                { time: "14:00", title: "Responder aos e-mails" }
                            ]
                            delegate: Item {
                                id: sample
                                required property var modelData
                                required property int index
                                y: index * preview.pitch
                                width: parent.width; height: preview.pitch
                                Row {
                                    x: theme.folder.previewInset
                                    anchors.verticalCenter: parent.verticalCenter
                                    spacing: theme.folder.previewGap
                                    // tamanhos da própria agenda: a prévia mostra a letra escolhida
                                    InkBox {
                                        width: theme.layout.boxSize; height: width
                                        anchors.verticalCenter: parent.verticalCenter
                                        seedKey: "pref.preview.box." + sample.index
                                    }
                                    Label {
                                        text: sample.modelData.time
                                        width: theme.layout.dateColumn
                                        anchors.verticalCenter: parent.verticalCenter
                                        font.pixelSize: theme.layout.lineTimeSize
                                        color: theme.palette.inkMuted
                                    }
                                    Label {
                                        text: sample.modelData.title
                                        anchors.verticalCenter: parent.verticalCenter
                                        font.pixelSize: theme.layout.bodySize
                                        InkMarker {
                                            z: -1
                                            visible: !!sample.modelData.important
                                            anchors.centerIn: parent
                                            width: parent.width + theme.folder.previewGap
                                            height: theme.layout.bodySize
                                            customColor: prefs.markerColor
                                            seedKey: "pref.preview.marker"
                                        }
                                    }
                                }
                                InkStar {
                                    visible: !!sample.modelData.important
                                    active: true
                                    anchors.right: parent.right
                                    anchors.rightMargin: theme.folder.previewInset
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: theme.layout.starSize; height: width
                                    seedKey: "pref.preview.star"
                                }
                            }
                        }
                    }
                }

                // ---------------- Agenda
                Column {
                    objectName: "prefAgenda"
                    visible: sp.tab === 1
                    width: parent.width
                    spacing: theme.folder.rowGap

                    FirstTitle { text: "Horário do dia" }
                    Row {
                        spacing: 10
                        Label { text: "Das"; anchors.verticalCenter: parent.verticalCenter }
                        NumberField {
                            objectName: "dayStart"
                            anchors.verticalCenter: parent.verticalCenter
                            value: prefs.dayStart
                            minValue: 0
                            maxValue: prefs.dayEnd - 6
                            digits: 2
                            fontSize: sp.textSize + 2
                            seedKey: "pref.dayStart"
                            onEdited: (v) => prefs.dayStart = v
                        }
                        Label { text: "às"; anchors.verticalCenter: parent.verticalCenter }
                        NumberField {
                            objectName: "dayEnd"
                            anchors.verticalCenter: parent.verticalCenter
                            value: prefs.dayEnd
                            minValue: prefs.dayStart + 6
                            maxValue: 24
                            digits: 2
                            fontSize: sp.textSize + 2
                            seedKey: "pref.dayEnd"
                            onEdited: (v) => prefs.dayEnd = v
                        }
                        Label { text: "horas"; anchors.verticalCenter: parent.verticalCenter }
                    }
                    Hint {
                        width: parent.width
                        text: "Escolha um intervalo de pelo menos 6 horas. O número 24 indica meia-noite. Uma tarefa fora desse horário "
                            + "aparece na primeira ou na última linha, com o horário em vermelho."
                    }

                    SettingsSection { text: "Linhas por hora" }
                    Choice {                   // 0 (o antigo "automático") vale 2
                        seedBase: "lph"
                        current: agenda.linesPerHour
                        options: [{ label: "1 linha", value: 1 }, { label: "2 linhas", value: 2 },
                                  { label: "3 linhas", value: 3 }, { label: "4 linhas", value: 4 }]
                        onPicked: (v) => prefs.linesPerHour = v
                    }
                    Hint {
                        width: parent.width
                        text: "Uma linha a cada " + agenda.minutesPerLine + " minutos, " + agenda.lineCount
                            + " na página; qualquer horário continua valendo. A altura das linhas vem do "
                            + "tamanho da letra (aba Aparência); se não couberem na folha, a agenda rola."
                    }

                    SettingsSection { text: "Próximas tarefas" }
                    Row {                      // um bilhete cheio de coisa distante ensina a ignorá-lo
                        spacing: 14
                        Label { width: theme.folder.upcomingLabelWidth; text: "Até"; anchors.verticalCenter: parent.verticalCenter }
                        Choice {
                            seedBase: "updays"
                            current: prefs.upcomingDays
                            options: [{ label: "15 dias", value: 15 }, { label: "30 dias", value: 30 },
                                      { label: "60 dias", value: 60 }, { label: "90 dias", value: 90 },
                                      { label: "sem limite", value: 0 }]
                            onPicked: (v) => prefs.upcomingDays = v
                        }
                    }
                    Hint {
                        width: parent.width
                        text: "Todas ou só as importantes: escolha no próprio bilhete, embaixo do título."
                    }

                    SettingsSection { text: "Ficha da tarefa" }
                    Row {
                        spacing: 14
                        Label { text: "Some sozinha após"; anchors.verticalCenter: parent.verticalCenter }
                        Choice {
                            seedBase: "cardidle"
                            current: prefs.cardIdleSec
                            options: [{ label: "30 seg", value: 30 }, { label: "1 min", value: 60 },
                                      { label: "2 min", value: 120 }, { label: "5 min", value: 300 },
                                      { label: "10 min", value: 600 }]
                            onPicked: (v) => prefs.cardIdleSec = v
                        }
                    }
                    Hint {
                        width: parent.width
                        text: "O post-it que abre ao clicar numa tarefa. O tempo conta sem uso: mexer nele recomeça a contagem."
                    }
                }

                // ---------------- Lembretes
                Column {
                    objectName: "prefLembretes"
                    visible: sp.tab === 2
                    width: parent.width
                    spacing: theme.folder.rowGap

                    FirstTitle { text: "Quando avisar" }
                    Hint {
                        width: parent.width
                        text: "Mesmo minimizada, a agenda volta ao primeiro plano e fica visível até você clicar nela."
                    }
                    // Desligar (ou "nunca", abaixo) passa pelo "Ei! Espera aí." (NeverAsk), que
                    // faz birra e oferece desinstalar.
                    Toggle {
                        objectName: "nagToggle"
                        text: "Ligar os lembretes"
                        checked: prefs.nagEnabled
                        seedKey: "pref.nag"
                        onToggled: {
                            if (prefs.nagEnabled) { neverAsk.ask(false); return }
                            prefs.nagEnabled = true
                        }
                    }
                    Toggle {
                        objectName: "autostartToggle"
                        visible: autostart.available
                        text: "Abrir a agenda quando o computador ligar"
                        checked: autostart.enabled
                        seedKey: "pref.autostart"
                        onToggled: autostart.setEnabled(!autostart.enabled)
                    }
                    Hint {
                        visible: autostart.error !== ""
                        width: parent.width
                        color: theme.palette.accent
                        text: autostart.error
                    }
                    Column {
                        spacing: 10
                        opacity: sp.nagOn ? 1.0 : 0.4
                        enabled: sp.nagOn
                        Row {
                            spacing: 14
                            Label { width: theme.folder.reminderLabelWidth; text: "Mostrar a agenda a cada"; anchors.verticalCenter: parent.verticalCenter }
                            Choice {
                                seedBase: "every"
                                current: prefs.nagIntervalMin
                                options: [{ label: "1 h", value: 60 }, { label: "2 h", value: 120 },
                                          { label: "3 h", value: 180 }, { label: "nunca", value: 0 }]
                                onPicked: (v) => {
                                    if (v === 0) { if (prefs.nagIntervalMin !== 0) neverAsk.ask(true) }
                                    else prefs.nagIntervalMin = v
                                }
                            }
                        }
                        Row {                  // com "nunca", não há aparição a cada X horas
                            spacing: 14
                            enabled: prefs.nagIntervalMin !== 0
                            opacity: enabled ? 1.0 : 0.4
                            Label { width: theme.folder.reminderLabelWidth; text: "Tarefas a considerar"; anchors.verticalCenter: parent.verticalCenter }
                            Choice {
                                seedBase: "scope"
                                current: prefs.nagScope
                                options: [{ label: "todas as de hoje", value: "today" },
                                          { label: "só as atrasadas", value: "overdue" }]
                                onPicked: (v) => prefs.nagScope = v
                            }
                        }
                        Row {
                            spacing: 14
                            Label { width: theme.folder.reminderLabelWidth; text: "Aviso por tarefa"; anchors.verticalCenter: parent.verticalCenter }
                            Choice {
                                seedBase: "lead"
                                current: prefs.reminderLeadMin
                                options: [{ label: "não", value: -1 }, { label: "na hora", value: 0 },
                                          { label: "5 min", value: 5 }, { label: "15 min", value: 15 },
                                          { label: "30 min", value: 30 }]
                                onPicked: (v) => prefs.reminderLeadMin = v
                            }
                        }
                    }

                    SettingsSection { text: "Não incomodar" }
                    Column {
                        spacing: 10
                        width: parent.width
                        opacity: sp.nagOn ? 1.0 : 0.4
                        enabled: sp.nagOn
                        Toggle {
                            text: "Não aparecer com um app em tela cheia (apresentação, vídeo, jogo)"
                            checked: prefs.blockFullscreen
                            seedKey: "pref.fullscreen"
                            onToggled: prefs.blockFullscreen = !prefs.blockFullscreen
                        }
                        Label { text: "Pausar os lembretes enquanto você estiver usando estes programas" }
                        Row {
                            spacing: 14
                            width: parent.width
                            Text {
                                textFormat: Text.PlainText
                                width: Math.min(implicitWidth, parent.width - chooseChip.width - 20)
                                anchors.verticalCenter: parent.verticalCenter
                                elide: Text.ElideRight
                                text: appCatalog.summary || "nenhum escolhido"
                                font.family: theme.fonts.body
                                font.pixelSize: sp.textSize
                                color: appCatalog.summary ? theme.palette.ink : theme.palette.inkFaint
                            }
                            MarkerAction {
                                id: chooseChip
                                objectName: "chooseApps"
                                seedKey: "pref.choose.apps"
                                padded: true
                                text: "escolher programas…"
                                onClicked: sp.openPicker()
                            }
                        }
                        Toggle {
                            text: "Assim que você sair do programa (fechar, minimizar ou trocar de janela), aparecer"
                            checked: prefs.showAfterBlocked
                            seedKey: "pref.after"
                            onToggled: prefs.showAfterBlocked = !prefs.showAfterBlocked
                        }
                    }

                    SettingsSection { text: "Teste de lembrete" }
                    Column {
                        spacing: 6
                        enabled: sp.nagOn
                        opacity: sp.nagOn ? 1.0 : 0.4
                        Row {
                            spacing: 14
                            MarkerAction {
                                seedKey: "pref.test"
                                padded: true
                                text: "Simular um aviso"
                                onClicked: { reminders.testIn(10); testStatus.text = "Minimize a agenda e espere 10 s…" }
                            }
                            MarkerAction {
                                objectName: "testNudge"
                                seedKey: "pref.testNudge"
                                padded: true
                                text: "Simular uma cutucada"
                                onClicked: { reminders.testNudgeIn(10); testStatus.text = "Minimize a agenda e espere 10 s…" }
                            }
                        }
                        Hint {
                            id: testStatus
                            text: "daqui a 10 s; respeita as regras de “não incomodar”"
                        }
                    }
                }

                // ---------------- Sincronização
                Flickable {
                    id: syncView
                    contentWidth: width
                    visible: sp.tab === 3
                    width: parent.width
                    height: parent.height
                    clip: true
                    contentHeight: googlePage.implicitHeight
                    interactive: contentHeight > height
                    boundsBehavior: Flickable.StopAtBounds
                    GooglePage {
                        id: googlePage
                        objectName: "googlePage"
                        width: syncView.width
                        embedded: true
                        marginX: 0
                        marginRight: 0
                    }
                    Rectangle {
                        parent: syncView
                        visible: parent.interactive
                        color: theme.palette.inkFaint
                        width: theme.folder.scrollWidth
                        anchors.right: parent.right
                        height: parent.height * parent.visibleArea.heightRatio
                        y: parent.height * parent.visibleArea.yPosition
                    }
                }

                // ---------------- Sobre (1.0.0-beta.1): versão, licenças, registros de erro
                Flickable {
                    id: aboutView
                    objectName: "prefSobre"
                    visible: sp.tab === 4
                    width: parent.width
                    height: parent.height
                    contentWidth: width
                    contentHeight: aboutCol.implicitHeight
                    clip: true
                    interactive: contentHeight > height
                    boundsBehavior: Flickable.StopAtBounds
                    Column {
                        id: aboutCol
                        width: aboutView.width - 10
                        spacing: theme.folder.rowGap

                        FirstTitle { text: about.appName }
                        Label {
                            objectName: "aboutVersion"
                            text: "versão " + about.version + (about.prerelease ? "  (versão de testes)" : "")
                        }
                        Hint {
                            width: parent.width
                            text: "Agenda pessoal flutuante, desenhada à mão, que aparece sozinha "
                                + "quando há o que fazer.\n" + about.copyright
                        }
                        MarkerAction {
                            seedKey: "about.home"
                            padded: true
                            text: "página do projeto no GitHub"
                            onClicked: about.openUrl(about.homepage)
                        }

                        SettingsSection { text: "Licença" }
                        Hint {
                            width: parent.width
                            text: "Software livre: você pode usar, estudar, modificar e redistribuir sob os termos "
                                + "da GNU General Public License, versão 3 (GPL-3.0-only). Distribuído SEM "
                                + "QUALQUER GARANTIA."
                        }
                        MarkerAction {
                            seedKey: "about.gpl"
                            padded: true
                            text: "ler a licença (GPL v3)"
                            onClicked: about.openLicense("LICENSE")
                        }

                        SettingsSection { text: "Feito com" }
                        Repeater {
                            model: about.thirdParty
                            delegate: Row {
                                required property var modelData
                                spacing: 10
                                Label {
                                    width: aboutCol.width * 0.52
                                    elide: Text.ElideRight
                                    text: modelData.name
                                }
                                MarkerAction {
                                    seedKey: "about.lic." + modelData.name
                                    text: modelData.license
                                    anchors.baseline: parent.children[0].baseline
                                    onClicked: modelData.file ? about.openLicense(modelData.file)
                                                              : about.openUrl(modelData.url)
                                }
                            }
                        }
                        Hint {
                            width: parent.width
                            text: "O Qt e o PySide6 são usados sob a LGPL v3, como bibliotecas separadas que podem "
                                + "ser substituídas. O código-fonte deles está em download.qt.io; os detalhes "
                                + "ficam em THIRD_PARTY_LICENSES.md."
                        }

                        SettingsSection { text: "Privacidade" }
                        Hint {
                            width: parent.width
                            text: "Suas tarefas ficam neste computador. Só com o Google Agenda conectado elas vão "
                                + "para a agenda “Agenda Insistente” da sua conta. Nada é enviado a outro lugar, "
                                + "e os registros de erro ficam aqui, sem títulos de tarefas."
                        }

                        SettingsSection { text: "Se algo der errado" }
                        Hint {
                            width: parent.width
                            text: (about.reportCount > 0
                                   ? "Há " + about.reportCount + (about.reportCount === 1 ? " relatório" : " relatórios")
                                     + " de erro guardado(s). "
                                   : "Nenhum erro registrado. ")
                                + "Para relatar um problema, copie as informações abaixo e mande junto com o "
                                + "que você estava fazendo."
                        }
                        Row {
                            spacing: 18
                            MarkerAction {
                                seedKey: "about.copy"
                                padded: true
                                text: "copiar as informações"
                                onClicked: copied.text = about.copyInfo()
                            }
                            MarkerAction {
                                seedKey: "about.logs"
                                padded: true
                                text: "abrir a pasta dos registros"
                                onClicked: about.openLogs()
                            }
                        }
                        Hint { id: copied; text: "" ; visible: text !== "" }
                        Hint {
                            width: parent.width
                            font.pixelSize: sp.hintSize * 0.9
                            text: about.systemInfo
                        }
                    }
                    Rectangle {
                        parent: aboutView
                        visible: parent.interactive
                        color: theme.palette.inkFaint
                        width: theme.folder.scrollWidth
                        anchors.right: parent.right
                        height: parent.height * parent.visibleArea.heightRatio
                        y: parent.height * parent.visibleArea.yPosition
                    }
                }
            }
        }
    }

    AppPicker {
        anchors.fill: parent
        visible: sp.pickerOpen
        onBack: sp.pickerOpen = false
    }
}
