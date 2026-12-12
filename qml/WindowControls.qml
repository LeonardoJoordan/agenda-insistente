import QtQuick
import PaperKit

// Minimizar e fechar, desenhados à mão no canto da folha.
// O × esconde na bandeja (o app continua rodando); encerrar é pelo menu da bandeja.
// Ficam discretos e ganham força quando o mouse passa por cima.
Row {
    id: controls
    spacing: 2

    InkGlyph {
        glyph: "minimize"
        width: 30; height: 30
        seedKey: "ctl.minimize"
        tone: minHover.hovered ? "ink" : "inkMuted"
        opacity: minHover.hovered ? 1.0 : 0.55
        TipHover { id: minHover; tip: "Minimizar" }
        TapHandler { onTapped: shell.minimizeApp() }
    }
    InkGlyph {
        glyph: "close"
        width: 30; height: 30
        seedKey: "ctl.close"
        tone: closeHover.hovered ? "accent" : "inkMuted"
        opacity: closeHover.hovered ? 1.0 : 0.55
        TipHover { id: closeHover; tip: "Esconder (a agenda continua na bandeja)" }
        TapHandler { onTapped: shell.hideToTray() }
    }
}
