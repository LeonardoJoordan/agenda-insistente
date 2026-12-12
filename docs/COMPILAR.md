# Compilar e empacotar

O mesmo `build.py` serve para os dois sistemas: compila com o Nuitka (pasta
`build/main.dist`) e, em seguida, monta o pacote do sistema em que está rodando.

| Sistema | Resultado |
|---|---|
| Windows | `build/AgendaInsistente-<versão>-instalador.exe` (Inno Setup, por usuário, sem administrador) |
| Linux | `build/AgendaInsistente-<versão>-x86_64.AppImage` (+ `.sha256`) |

A versão vem de `agenda/__init__.py` (`__version__`). Não há nada para trocar no código
entre um sistema e outro.

## Antes de tudo: o cliente do Google

O arquivo `agenda/google_client.json` (cliente OAuth "App para computador" do projeto)
**não está no git**. Copie-o para essa pasta em cada computador onde for compilar. O
`build.py` se recusa a compilar sem ele; para um pacote sem Google embutido (cada pessoa
usa um cliente próprio), rode com `--sem-google`.

## Windows 11

Uma vez:

1. Python 3.13 de 64 bits (python.org), com "Add python.exe to PATH".
2. Inno Setup 6 (jrsoftware.org). O `build.py` procura o `ISCC.exe` no PATH e nas pastas
   padrão de instalação.
3. Um compilador C: na primeira compilação o Nuitka oferece baixar o MinGW sozinho
   (`--assume-yes-for-downloads` já aceita). Com o Visual Studio Build Tools instalado,
   ele usa o MSVC.

Na pasta do projeto (PowerShell ou cmd):

```bat
py -3.13 -m venv .venv-build
.venv-build\Scripts\python -m pip install -U pip
.venv-build\Scripts\python -m pip install -r requirements-build.txt
copy C:\caminho\do\cliente.json agenda\google_client.json
.venv-build\Scripts\python build.py
```

Use um venv **só para compilar**: o `build.py` se recusa se encontrar o pacote `PySide6`
completo ou os Addons (o programa usa só o PySide6-Essentials).

O instalador:

- instala em `%LOCALAPPDATA%\Programs\Agenda Insistente`, sem pedir administrador;
- cria o atalho no menu Iniciar e, se marcado, na Área de Trabalho;
- "Abrir a agenda quando o computador ligar" vem marcado (valor `Agenda Insistente` em
  `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`, o mesmo da caixa em
  Preferências → Lembretes). Numa atualização, vale o que estiver nas preferências;
- antes de atualizar ou desinstalar, fecha a agenda aberta com `AgendaInsistente.exe --sair`;
- na desinstalação, pergunta se apaga também os dados (desmarcado por padrão). Os dados
  ficam em `%APPDATA%\AgendaInsistente` (banco), `%LOCALAPPDATA%\AgendaInsistente`
  (registros, credenciais do Google) e `HKCU\Software\AgendaInsistente` (preferências).

Linha de comando e MCP no Windows: `agendactl.cmd` na pasta do programa
(`"%LOCALAPPDATA%\Programs\Agenda Insistente\agendactl.cmd" status`). Para um cliente MCP,
o comando é o próprio executável com os argumentos `ctl mcp`.

O instalador não é assinado: o Windows SmartScreen avisa "O Windows protegeu o computador"
até o programa ganhar reputação (ou ser assinado com um certificado de código).

## Linux

Uma vez: Python 3.13, `gcc`, `patchelf` (`sudo apt install build-essential patchelf`) e o
`appimagetool` (https://github.com/AppImage/appimagetool/releases), salvo como
`./appimagetool` na raiz do projeto (fora do git) com `chmod +x`, ou indicado em
`APPIMAGETOOL=/caminho`. `ccache` acelera as compilações seguintes.

```bash
python3.13 -m venv .venv-build
.venv-build/bin/pip install -U pip
.venv-build/bin/pip install -r requirements-build.txt
cp /caminho/do/cliente.json agenda/google_client.json
.venv-build/bin/python build.py
```

O AppImage roda direto (`chmod +x` e dois cliques). Não instala atalho no menu sozinho;
"Abrir a agenda quando o computador ligar" (Preferências → Lembretes) cria
`~/.config/autostart/agenda-insistente.desktop` apontando para o AppImage, e o caminho se
atualiza se o arquivo mudar de pasta. Linha de comando: `./AgendaInsistente-….AppImage ctl -h`.

O AppImage carrega a glibc da máquina onde foi compilado como mínimo: compilado no Mint 22
(Ubuntu 24.04, glibc 2.39), não roda em distribuições mais antigas que isso.

## Opções do build.py

| Opção | Efeito |
|---|---|
| `--sem-pacote` | só a pasta `build/main.dist` |
| `--so-pacote` | só o instalador/AppImage, reaproveitando `build/main.dist` |
| `--sem-google` | sem o cliente OAuth embutido |

`AGENDA_BUILD_JOBS` limita os processos do compilador C (padrão: até 4).

## Conferir o pacote

O `build.py` confere se os arquivos principais estão na pasta e roda `--version` no
executável. Depois, à mão:

1. `AgendaInsistente --demo` abre a demonstração (banco separado, sem Google).
2. Preferências → Sobre mostra a versão; "abrir a pasta dos registros" funciona.
3. Preferências → Sincronização mostra só "Conta → conectar" (cliente embutido).
4. `AgendaInsistente ctl --version` (Windows: `agendactl.cmd --version`).
5. Instalar por cima de uma versão aberta: ela fecha sozinha, e os dados continuam.

O roteiro completo está em [ROTEIRO_DE_TESTES.md](ROTEIRO_DE_TESTES.md).
