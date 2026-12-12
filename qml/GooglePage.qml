import QtQuick
import QtQuick.Dialogs
import PaperKit

// Google Agenda, aberta pelas preferências: o arquivo do cliente OAuth, a conta, a
// agenda das tarefas (mão dupla) e quais outras agendas aparecem (só leitura).
// O estado e as ações estão em `google` (agenda/gsync.py).
Item {
    id: gp
    signal back()
    implicitHeight: sections.y + sections.implicitHeight

    // embedded: dentro da aba "Sincronização" das preferências (sem "voltar" nem título)
    property bool embedded: false
    property real marginX: 70
    property real marginRight: 50
    readonly property real textSize: theme.layout.settingsTextSize
    readonly property real hintSize: theme.layout.settingsHintSize
    property string fileError: ""
    property bool confirmDisconnect: false
    property bool confirmDiscard: false
    // o cliente OAuth vem com a agenda: a pessoa só conecta a conta
    readonly property bool bundled: google.clientSource === "bundled"

    component Hint: Text {
        textFormat: Text.PlainText
        font.family: theme.fonts.body
        font.pixelSize: gp.hintSize
        color: theme.palette.inkMuted
        wrapMode: Text.WordWrap
    }
    component Label: Text {
        textFormat: Text.PlainText
        font.family: theme.fonts.body
        font.pixelSize: gp.textSize
        color: theme.palette.ink
    }
    component Chip: MarkerAction {
        padded: true
        opacity: enabled ? 1 : 0.4
    }

    FileDialog {
        id: clientDialog
        title: "Arquivo do cliente OAuth do Google (JSON)"
        nameFilters: ["JSON (*.json)", "Todos os arquivos (*)"]
        onAccepted: gp.fileError = google.setClientFile(selectedFile.toString())
    }
    Timer {
        id: confirmTimer
        interval: theme.pending.confirmMs
        onTriggered: { gp.confirmDisconnect = false; gp.confirmDiscard = false }
    }

    InkArrow {
        id: backArrow
        visible: !gp.embedded
        direction: -1
        x: 64; y: 30; width: 24; height: 30
        seedKey: "google.back"
    }
    Text {
        textFormat: Text.PlainText
        visible: !gp.embedded
        anchors.left: backArrow.right; anchors.leftMargin: 2
        anchors.verticalCenter: backArrow.verticalCenter
        text: "voltar"
        font.family: theme.fonts.body
        font.pixelSize: gp.textSize
        color: theme.palette.inkMuted
    }
    Item {
        objectName: "googleBack"
        visible: !gp.embedded
        x: backArrow.x; y: backArrow.y; width: 90; height: backArrow.height
        TapHandler { onTapped: gp.back() }
        HoverHandler { cursorShape: Qt.PointingHandCursor }
    }

    Text {
        textFormat: Text.PlainText
        id: heading
        text: "GOOGLE AGENDA"
        visible: !gp.embedded
        anchors.horizontalCenter: parent.horizontalCenter
        y: gp.embedded ? 0 : 62
        height: gp.embedded ? 0 : implicitHeight
        font.family: theme.fonts.display
        font.pixelSize: theme.layout.settingsSectionSize + 9
        font.bold: true
        color: theme.palette.title
    }
    Hint {
        id: sub
        x: gp.embedded ? gp.marginX : (parent.width - width) / 2
        anchors.top: heading.bottom
        width: parent.width - gp.marginX - (gp.embedded ? gp.marginRight : gp.marginX)
        horizontalAlignment: gp.embedded ? Text.AlignLeft : Text.AlignHCenter
        text: "A agenda “" + google.ownCalendar + "” sincroniza suas tarefas entre dispositivos. "
            + "As demais agendas são só para leitura e usam o horário de Brasília."
    }

    Column {
        id: sections
        x: gp.marginX
        anchors.top: sub.bottom; anchors.topMargin: 8
        width: parent.width - gp.marginX - gp.marginRight
        spacing: 9

        // 1. cliente OAuth. Com o cliente do pacote ("bundled"), a pessoa só conecta:
        // esta parte some e o arquivo próprio vira opção no fim da página.
        SettingsSection { text: "1. Cliente do Google Cloud"; visible: !gp.bundled }
        Hint {
            visible: !google.configured
            width: parent.width
            text: "No Google Cloud Console: crie um projeto, ative a Google Calendar API, configure a tela "
                + "de consentimento e publique em “Produção” (em “Teste” a autorização vence em 7 dias). "
                + "Depois crie uma credencial OAuth do tipo “App para computador” e baixe o JSON. "
                + "Passo a passo no README."
        }
        Row {
            spacing: 14
            visible: !gp.bundled
            Label {
                visible: google.configured
                anchors.verticalCenter: parent.verticalCenter
                text: google.clientSource === "own" ? "arquivo do cliente próprio instalado"
                                                    : "arquivo do cliente instalado"
            }
            Chip {
                objectName: "googleClientFile"
                text: google.configured ? "trocar arquivo…" : "escolher o arquivo JSON…"
                seedKey: "google.client"
                onClicked: clientDialog.open()
            }
        }
        Hint {
            width: parent.width
            visible: !gp.bundled && (!google.configured || gp.fileError !== "")
            color: gp.fileError ? theme.palette.accent : theme.palette.inkMuted
            text: gp.fileError || "ou no terminal: agendactl google-cliente ARQUIVO.json"
        }

        // 2. conta
        SettingsSection { text: gp.bundled ? "1. Conta" : "2. Conta" }
        Row {
            spacing: 14
            visible: !google.connected
            enabled: google.configured && google.busy === ""
            Chip {
                objectName: "googleConnect"
                text: "conectar (abre o navegador)…"
                seedKey: "google.connect"
                enabled: parent.enabled
                onClicked: google.connectAccount()
            }
            Hint {
                anchors.verticalCenter: parent.verticalCenter
                text: google.busy === "connect" ? "esperando a autorização no navegador…"
                    : google.configured ? "use a mesma conta nos outros computadores"
                    : "primeiro o arquivo do cliente"
            }
        }
        Chip {
            objectName: "googleCancel"
            visible: google.busy === "connect"
            text: "cancelar"
            seedKey: "google.cancel"
            onClicked: google.cancelConnect()
        }
        Column {
            visible: google.connected
            spacing: 8
            width: parent.width
            Label {
                width: parent.width
                elide: Text.ElideRight
                text: "Conectada" + (google.account ? ": " + google.account : "")
            }
            Hint {
                text: google.busy === "sync" ? "sincronizando…"
                    : google.lastSync ? "última sincronização: " + google.lastSync
                    : "ainda não sincronizou"
            }
            // tarefas (mão dupla)
            Label {
                objectName: "googleTasks"
                visible: google.twoWay === "on"
                width: parent.width
                wrapMode: Text.WordWrap
                text: "Tarefas na agenda “" + google.ownCalendar + "”"
                    + (google.toSend > 0 ? " · esperando envio: " + google.toSend : "")
            }
            Hint {
                visible: google.twoWay === "starting"
                text: "ligando a agenda das tarefas…"
            }
            Column {
                objectName: "googleReconnect"
                visible: google.twoWay === "reconnect"
                width: parent.width
                spacing: 6
                Hint {
                    width: parent.width
                    color: theme.palette.accent
                    text: "Esta autorização é de antes das tarefas sincronizadas: só lê. Conecte de novo "
                        + "para as tarefas irem para o Google (o navegador vai pedir a permissão nova)."
                }
                Row {
                    spacing: 14
                    Chip {
                        text: "conectar de novo…"
                        seedKey: "google.reconnect"
                        enabled: google.busy === ""
                        onClicked: google.connectAccount()
                    }
                    Chip {
                        visible: google.busy === "connect"
                        text: "cancelar"
                        seedKey: "google.cancel2"
                        onClicked: google.cancelConnect()
                    }
                }
            }
            Column {
                objectName: "googleChoice"
                visible: google.twoWay === "choice"
                width: parent.width
                spacing: 6
                Hint {
                    width: parent.width
                    color: theme.palette.accent
                    text: "A agenda “" + google.ownCalendar + "” já existe no Google (de outro computador) "
                        + "e este tem " + google.needsChoice + (google.needsChoice === 1 ? " tarefa que não está"
                        : " tarefas que não estão") + " lá. O que fazer com elas?"
                }
                Row {
                    spacing: 14
                    Chip {
                        objectName: "googleMerge"
                        text: "juntar com o Google"
                        seedKey: "google.merge"
                        enabled: google.busy === ""
                        onClicked: google.resolveChoice("merge")
                    }
                    Chip {
                        objectName: "googleDiscard"
                        text: gp.confirmDiscard ? "clique de novo para apagar as daqui" : "usar só o que está no Google"
                        seedKey: "google.discard"
                        danger: true
                        marked: hovered || gp.confirmDiscard
                        enabled: google.busy === ""
                        onClicked: {
                            if (!gp.confirmDiscard) { gp.confirmDiscard = true; confirmTimer.restart(); return }
                            gp.confirmDiscard = false
                            google.resolveChoice("discard")
                        }
                    }
                }
                Hint { text: "Antes de qualquer um, a agenda guarda uma cópia do banco." }
            }
            Row {
                spacing: 14
                Chip {
                    objectName: "googleSync"
                    text: "sincronizar agora"
                    seedKey: "google.sync"
                    enabled: google.busy === ""
                    onClicked: google.syncNow()
                }
                Chip {
                    objectName: "googleDisconnect"
                    text: gp.confirmDisconnect ? "clique de novo para desconectar" : "desconectar"
                    seedKey: "google.disconnect"
                    danger: true
                    marked: hovered || gp.confirmDisconnect
                    enabled: google.busy === ""
                    onClicked: {
                        if (!gp.confirmDisconnect) { gp.confirmDisconnect = true; confirmTimer.restart(); return }
                        gp.confirmDisconnect = false
                        google.disconnectAccount()
                    }
                }
            }
        }
        Hint {
            objectName: "googleError"
            width: parent.width
            visible: google.error !== ""
            color: theme.palette.accent
            text: google.error
        }

        // 3. agendas
        SettingsSection { text: (gp.bundled ? "2." : "3.") + " Outras agendas (só leitura)"; visible: google.calendars.length > 0 }
        Hint {
            visible: google.calendars.length > 0
            width: parent.width
            text: "“nas próximas”: a agenda aparece no bilhete Próximas tarefas (datas comemorativas "
                + "dos feriados nunca aparecem lá)."
        }
        Repeater {
            model: google.calendars
            delegate: Item {
                id: calRow
                required property var modelData
                objectName: "googleCal." + modelData.summary
                width: parent.width
                height: 26
                Row {
                    id: pick
                    spacing: 8
                    anchors.verticalCenter: parent.verticalCenter
                    InkBox {
                        width: 22; height: 22
                        anchors.verticalCenter: parent.verticalCenter
                        checked: calRow.modelData.selected
                        seedKey: "google.cal." + calRow.modelData.id
                    }
                    InkGlyph {
                        glyph: "dot"
                        width: theme.google.dotSize + 3; height: theme.google.dotSize + 3
                        anchors.verticalCenter: parent.verticalCenter
                        customColor: calRow.modelData.color || theme.google.dotFallback
                        seedKey: "google.cal.dot." + calRow.modelData.id
                    }
                    Label {
                        anchors.verticalCenter: parent.verticalCenter
                        width: Math.min(implicitWidth, calRow.width - upcomingToggle.width - 60)
                        elide: Text.ElideRight
                        text: calRow.modelData.summary + (calRow.modelData.primary ? "  (principal)" : "")
                    }
                    TapHandler { onTapped: google.setCalendarSelected(calRow.modelData.id, !calRow.modelData.selected) }
                    HoverHandler { cursorShape: Qt.PointingHandCursor }
                }
                Row {
                    id: upcomingToggle
                    objectName: "googleUpcoming." + calRow.modelData.summary
                    visible: calRow.modelData.selected
                    spacing: 6
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    InkBox {
                        width: 18; height: 18
                        anchors.verticalCenter: parent.verticalCenter
                        checked: calRow.modelData.in_upcoming
                        seedKey: "google.up." + calRow.modelData.id
                    }
                    Hint { text: "nas próximas"; anchors.verticalCenter: parent.verticalCenter }
                    TapHandler { onTapped: google.setCalendarUpcoming(calRow.modelData.id, !calRow.modelData.in_upcoming) }
                    HoverHandler { cursorShape: Qt.PointingHandCursor }
                }
            }
        }
    
        // avançado: usar um cliente OAuth próprio no lugar do que vem com a agenda
        Hint {
            objectName: "googleOwnClient"
            visible: gp.bundled && !google.connected
            topPadding: 10
            width: parent.width
            text: "avançado: usar um cliente OAuth próprio do Google Cloud…"
            font.underline: ownHover.hovered
            HoverHandler { id: ownHover; cursorShape: Qt.PointingHandCursor }
            TapHandler { onTapped: clientDialog.open() }
        }
        Hint {
            visible: gp.bundled && gp.fileError !== ""
            width: parent.width
            color: theme.palette.accent
            text: gp.fileError
        }
    }
}
