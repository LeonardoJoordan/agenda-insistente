import QtQuick

// Post-it não cai sempre no mesmo lugar (1.1.0, pedido do usuário: "dar a ideia de
// movimento, e não de um item estático"). Cada abertura sorteia um deslocamento e uma
// inclinação pequenos (tokens theme.postit). Não é pintura: aqui pode haver sorteio.
//
// Uso: PostItJitter { id: jit } ; no open(): jit.shuffle(); no post-it:
//   anchors.horizontalCenterOffset: jit.dx; anchors.verticalCenterOffset: jit.dy
//   angle: base + jit.da (só os post-its de papel colante; os de fita só se deslocam)
QtObject {
    property real dx: 0
    property real dy: 0
    property real da: 0
    function shuffle() {
        dx = (Math.random() * 2 - 1) * theme.postit.jitterX
        dy = (Math.random() * 2 - 1) * theme.postit.jitterY
        da = (Math.random() * 2 - 1) * theme.postit.jitterAngle
    }
}
