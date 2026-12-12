import QtQuick

// Área "vazia" do papel: arrastar move o app; botão direito abre o menu.
MouseArea {
    acceptedButtons: Qt.LeftButton | Qt.RightButton
    onPressed: (mouse) => {
        forceActiveFocus()          // tira o foco de um campo em edição (e grava)
        if (mouse.button === Qt.RightButton)
            shell.showMenu()
        else
            Window.window.startSystemMove()
    }
}
