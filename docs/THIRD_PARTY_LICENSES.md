# Licenças e avisos de terceiros

Inventário da 1.0.0-beta.1, feito a partir do ambiente de desenvolvimento (Linux x86_64,
Python 3.13.11, PySide6-Essentials 6.11.1). **Ainda não confere os binários do Windows nem
os pacotes Linux:** a lista de arquivos de cada pacote deve ser comparada com esta tabela em
cada release.

| Componente | Versão | Licença e texto |
|---|---|---|
| Qt 6 (Core, Gui, Widgets, Network, Qml, Quick, Quick Dialogs) | 6.11.1, trazido pelo PySide6-Essentials | GNU LGPL v3 para os módulos usados (opção LGPL da edição comunitária). Texto em `licenses/LGPL-3.0-only.txt`; GPL v3 em `LICENSE`. Os avisos de terceiros embutidos no próprio Qt (bibliotecas nativas) não vêm nos metadados do wheel e precisam ser reunidos a partir dos fontes oficiais antes do primeiro release público. |
| PySide6-Essentials e Shiboken6 | 6.11.1 | LGPL v3 (ou GPL v2/v3); usados sob a LGPL v3. |
| Python | 3.13.11 (vai junto nos pacotes compilados) | PSF License e avisos históricos em `licenses/PYTHON-3.13.11-LICENSE.txt`. Trocar o texto se o runtime distribuído mudar de versão. |
| tzdata | só no Windows | Apache 2.0 (base de fusos da IANA, domínio público). |
| Fredericka the Great | fonte em `fonts/` | SIL Open Font License 1.1, `fonts/OFL-FrederickatheGreat.txt`. |
| Kalam | fonte em `fonts/` | SIL Open Font License 1.1, `fonts/OFL-Kalam.txt`. |
| Patrick Hand | fonte em `fonts/` | SIL Open Font License 1.1, `fonts/OFL-PatrickHand.txt`. |
| Frases do dia | `data/frases.json` | Textos próprios do projeto (GPL-3.0-only) e provérbios de domínio público, sem autores. |

Ferramentas de compilação (Nuitka, PyInstaller ou pyside6-deploy) entram aqui quando forem
escolhidas, com a licença do runtime que elas deixam dentro do pacote.

## Condições práticas da LGPL v3 para o Qt e o PySide6

- manter as bibliotecas do Qt e do PySide6 como arquivos separados, substituíveis por versões
  compatíveis modificadas (não as embutir num executável único que impeça a troca);
- entregar os textos da GPL v3 e da LGPL v3 e os avisos dos componentes distribuídos;
- informar que o usuário pode obter, modificar e substituir esses componentes;
- oferecer o código-fonte da versão exata das bibliotecas LGPL distribuídas. Fontes oficiais:
  <https://download.qt.io/official_releases/QtForPython/> e
  <https://download.qt.io/official_releases/qt/>;
- não aplicar EULA, DRM ou outra restrição que retire os direitos dados pela LGPL.

Para trocar as bibliotecas Qt num pacote instalado: feche a agenda, faça uma cópia da pasta de
instalação e substitua só os arquivos do Qt e do PySide6 por uma compilação compatível. A LGPL
não obriga o autor a garantir que a versão modificada funcione.

## Referências

- Licenças do Qt for Python: <https://doc.qt.io/qtforpython-6/licenses.html>
- GNU LGPL v3: <https://www.gnu.org/licenses/lgpl-3.0.html>
- GNU GPL v3: <https://www.gnu.org/licenses/gpl-3.0.html>
- Licença do Python: <https://docs.python.org/3/license.html>
- SIL Open Font License: <https://openfontlicense.org>
