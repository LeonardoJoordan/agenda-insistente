"""Preferências do usuário, guardadas em QSettings (grupo "prefs") e expostas ao QML.

Cada preferência é uma propriedade com sinal próprio; gravar é imediato.
Os valores padrão ficam em DEFAULTS, num lugar só.
"""
from __future__ import annotations

from PySide6.QtCore import Property, QObject, QSettings, Signal

DEFAULTS: dict[str, object] = {
    "markerColor": "#7FC3EA",       # cor do marca-texto das importantes
    "upcomingMode": "important",    # "important" | "all"
    "upcomingDays": 30,             # próximas: só o que acontece até N dias à frente (0 = sem limite)
    "cardIdleSec": 120,             # a ficha da tarefa some sozinha depois de N segundos sem uso
    "dayStart": 6,                  # horário do dia na página: começa nesta hora (0–23) …
    "dayEnd": 24,                   # … e termina nesta (1–24); pelo menos MIN_DAY_HOURS
    "linesPerHour": 0,              # 1 a 4; 0 (o antigo "automático") vale 2
    "fontSize": 14,                 # letra das tarefas (= theme type.baseSize); a linha acompanha
    "nagEnabled": True,             # o diferencial: a agenda aparece sozinha
    "nagIntervalMin": 120,          # aparecer a cada N minutos se houver pendências; 0 = nunca
                                    # (nem isso nem as cutucadas; o aviso por tarefa continua)
    "nagScope": "today",            # "today" (não concluídas de hoje) | "overdue" (horário já passou)
    "reminderLeadMin": 5,           # aviso antes de cada tarefa; -1 = desligado, 0 = na hora
    "blockFullscreen": True,        # não aparecer com app em tela cheia
    "blockedApps": "",              # JSON [{id, name, icon, keys}] (agenda/apps.py)
    "showAfterBlocked": True,       # ao sair do programa que bloqueava (fechar, minimizar, trocar), aparecer
}


# O que cada preferência significa e quais valores a tela oferece (a linha de comando
# e o MCP só aceitam estes, para a tela sempre saber mostrar o que foi gravado).
PREF_INFO: dict[str, dict] = {
    "markerColor": {"desc": "cor do marca-texto das tarefas importantes (#RRGGBB)", "choices": "marker"},
    "upcomingMode": {"desc": "bilhete Próximas tarefas: só as importantes ou todas",
                     "choices": ["important", "all"]},
    "upcomingDays": {"desc": "bilhete Próximas tarefas: só o que acontece nos próximos N dias "
                             "(0 = sem limite)", "choices": [15, 30, 60, 90, 0]},
    "cardIdleSec": {"desc": "ficha da tarefa (post-it sobre as Próximas tarefas): some sozinha depois "
                            "de N segundos sem uso", "choices": [30, 60, 120, 300, 600]},
    "dayStart": {"desc": "horário do dia: a página começa nesta hora (0–23)",
                 "choices": list(range(0, 24))},
    "dayEnd": {"desc": "horário do dia: a página termina nesta hora (1–24; 24 = meia-noite)",
               "choices": list(range(1, 25))},
    "linesPerHour": {"desc": "linhas por hora na página: 1, 2 (uma a cada meia hora), 3 (20 min) ou "
                             "4 (15 min); 0 vale 2", "choices": [0, 1, 2, 3, 4]},
    "fontSize": {"desc": "tamanho da letra das tarefas (12–24; padrão 14). A altura das linhas "
                         "acompanha; se a faixa do dia não couber na folha, a pauta rola",
                 "choices": list(range(12, 25))},
    "nagEnabled": {"desc": "a agenda aparece sozinha na tela (lembretes)"},
    "nagIntervalMin": {"desc": "com tarefas por fazer, aparecer a cada N minutos; 0 = nunca (sem isso e sem as "
                                "cutucadas; o aviso antes de cada tarefa continua)",
                       "choices": [60, 120, 180, 0]},
    "nagScope": {"desc": "o que conta como por fazer: todas as de hoje ou só as atrasadas",
                 "choices": ["today", "overdue"]},
    "reminderLeadMin": {"desc": "avisar N minutos antes de cada tarefa (-1 = não, 0 = na hora)",
                        "choices": [-1, 0, 5, 15, 30]},
    "blockFullscreen": {"desc": "não aparecer com um programa em tela cheia"},
    "blockedApps": {"desc": "programas com prioridade (não aparecer enquanto um deles é a janela em uso); "
                            "use a ferramenta própria para escolher"},
    "showAfterBlocked": {"desc": "aparecer assim que você sair do programa que impedia (fechar, minimizar ou "
                                  "trocar de janela)"},
}


def validate(key: str, value, marker_choices: list[str] | None = None):
    """Confere e converte um valor vindo de fora (texto da linha de comando, JSON do
    MCP). Levanta ValueError com a explicação."""
    if key not in DEFAULTS:
        raise ValueError(f"Preferência desconhecida: {key}. Existem: {', '.join(DEFAULTS)}.")
    default = DEFAULTS[key]
    if isinstance(default, bool):
        txt = str(value).strip().lower()
        if isinstance(value, bool):
            v = value
        elif txt in ("1", "true", "sim", "yes", "on", "ligado"):
            v = True
        elif txt in ("0", "false", "nao", "não", "no", "off", "desligado"):
            v = False
        else:
            raise ValueError(f"{key} é sim/não (true/false).")
    elif isinstance(default, int):
        try:
            v = int(value)
        except (TypeError, ValueError):
            raise ValueError(f"{key} é um número inteiro.") from None
    else:
        v = str(value).strip()
    choices = PREF_INFO.get(key, {}).get("choices")
    if choices == "marker":
        import re
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", v):
            raise ValueError(f"{key} é uma cor #RRGGBB.")
        if marker_choices and v.lower() not in [c.lower() for c in marker_choices]:
            raise ValueError(f"{key}: escolha uma das cores do marca-texto: {', '.join(marker_choices)}.")
    elif choices and v not in choices:
        raise ValueError(f"{key}: valores aceitos: {', '.join(map(str, choices))}.")
    return v


MIN_DAY_HOURS = 6     # a faixa do dia tem pelo menos 6 horas


def day_view(start_h: int, end_h: int) -> tuple[int, int]:
    """Faixa do dia em minutos da página, corrigida: dentro de 00–24 e com pelo menos
    MIN_DAY_HOURS (se o fim não couber depois do início, ele anda)."""
    s = max(0, min(24 - MIN_DAY_HOURS, int(start_h)))
    e = max(s + MIN_DAY_HOURS, min(24, int(end_h)))
    return s * 60, e * 60


class _PreferencesBase(QObject):

    def __init__(self, persist: bool = True, parent=None):
        super().__init__(parent)
        self._persist = persist
        self._s = QSettings()
        self._v: dict[str, object] = {}
        for key, default in DEFAULTS.items():
            raw = self._s.value(f"prefs/{key}", default) if persist else default
            self._v[key] = _coerce(raw, default)

    def get(self, key: str):
        return self._v[key]

    def set(self, key: str, value) -> None:
        value = _coerce(value, DEFAULTS[key])
        if self._v[key] == value:
            return
        self._v[key] = value
        if self._persist:
            self._s.setValue(f"prefs/{key}", value)
            self._s.sync()        # outros processos (app, linha de comando) leem o arquivo
        getattr(self, key + "Changed").emit()
        self.changed.emit(key)

    def settings_file(self) -> str:
        return self._s.fileName()

    def reload(self) -> None:
        """Relê o arquivo (gravado por outro processo, ex.: linha de comando/MCP)."""
        if not self._persist:
            return
        self._s.sync()
        for key, default in DEFAULTS.items():
            value = _coerce(self._s.value(f"prefs/{key}", default), default)
            if self._v[key] != value:
                self._v[key] = value
                getattr(self, key + "Changed").emit()
                self.changed.emit(key)



def _coerce(raw, default):
    """QSettings devolve texto no Linux; converte para o tipo do padrão."""
    if isinstance(default, bool):
        return raw if isinstance(raw, bool) else str(raw).lower() in ("1", "true", "yes")
    if isinstance(default, int):
        try:
            return int(raw)
        except (TypeError, ValueError):
            return default
    return str(raw)


def _namespace() -> dict:
    ns: dict[str, object] = {"changed": Signal(str)}      # nome da preferência alterada
    for key, default in DEFAULTS.items():
        sig = Signal()
        typ = bool if isinstance(default, bool) else int if isinstance(default, int) else str
        ns[key + "Changed"] = sig
        ns[key] = Property(typ, (lambda k: lambda self: self._v[k])(key),
                           (lambda k: lambda self, v: self.set(k, v))(key), notify=sig)
    return ns


# Sinais e propriedades precisam existir na criação da classe para o Qt vê-los.
Preferences = type("Preferences", (_PreferencesBase,), _namespace())
