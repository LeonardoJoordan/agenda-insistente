# Google Agenda para todos: o que fazer no Google Cloud

Desde a 1.0.0-beta.1, o programa leva o cliente OAuth do projeto. Quem instala só clica em
"conectar". O código está pronto; o que falta é a configuração do projeto no Google Cloud,
que só o dono do projeto faz, em <https://console.cloud.google.com> → **Google Auth Platform**.

## 1. Sair do modo "Teste" (necessário já para a versão de testes)

Em modo **Teste**, só as contas da lista "Usuários de teste" conseguem conectar, e a
autorização vence em 7 dias.

1. **Branding:** nome do app **Agenda Insistente**, e-mail de suporte e, se quiser, o
   logotipo. Sem pedir a verificação, nome e logotipo não aparecem para os outros: a tela
   mostra o aviso de app não verificado.
2. **Acesso a dados:** confira que os dois escopos estão listados:
   `.../auth/calendar.readonly` e `.../auth/calendar.app.created`. O console mostra se cada um
   é "sensível". O `calendar.readonly` é sensível; a classificação do `calendar.app.created`
   não foi confirmada.
3. **Público-alvo:** **Publicar app** (de "Teste" para "Em produção").

Depois disso, qualquer conta Google consegue conectar, com duas condições enquanto o app não
for verificado:

- aparece a tela **"O Google não verificou este app"**, e a pessoa precisa clicar em
  **Avançado → Acessar Agenda Insistente (não seguro)**;
- vale o limite de **100 usuários novos** em toda a vida do projeto, que não volta a zero.
  Para uma rodada de testes, sobra.

## 2. Verificação (para distribuir de verdade)

Para tirar o aviso e o limite, peça a verificação dos escopos sensíveis no mesmo console.
O Google pede:

- **página inicial** num domínio **seu** (regra do Google: "a página inicial deve estar num
  domínio verificado que você possui"; por isso o `github.com` não serve): o GitHub Pages do
  repositório, `https://leonardojoordan.github.io/agenda-insistente/` (`docs/index.md`);
- **política de privacidade** no mesmo domínio, com link na página inicial:
  `https://leonardojoordan.github.io/agenda-insistente/PRIVACIDADE.html`
  (`docs/PRIVACIDADE.md`);
- **domínio autorizado** `leonardojoordan.github.io`, com a posse confirmada no Google Search
  Console (propriedade por prefixo de URL, com a meta tag ou o arquivo HTML que o Search
  Console der, colocado em `docs/`). Não foi confirmado se o Google aceita um `*.github.io`
  na verificação;
- **justificativa de cada escopo** e um **vídeo** (YouTube, pode ser não listado) mostrando a
  tela de consentimento e o uso de cada permissão na agenda;
- prazo: em geral alguns dias úteis para escopos sensíveis. Escopos "restritos" (não é o caso
  da agenda) exigem também uma auditoria de segurança.

Justificativa sugerida (em inglês, como o formulário pede):

- `calendar.readonly`: "The app shows the user's own calendar events (read-only) on the
  desktop daily planner, next to the tasks, so the day can be planned in one place."
- `calendar.app.created`: "The app creates one secondary calendar named 'Agenda Insistente'
  and syncs the user's planner tasks to it, so the same tasks appear on the user's other
  computers and phone. It never modifies other calendars."

## 3. O arquivo do cliente no pacote

O JSON do cliente ("App para computador") fica em `agenda/google_client.json`, **fora do
git** (`.gitignore`). Para compilar em outra máquina (Windows), copie esse arquivo para lá à
mão. Ele também está em `~/.config/AgendaInsistente/Agenda/google_client.json` no
computador de desenvolvimento.

- Sem esse arquivo, o pacote funciona, mas a aba Sincronização volta a pedir o cliente de
  cada pessoa.
- O "client secret" de um app de desktop não é confidencial para o Google, mas ficar fora do
  repositório evita que versões modificadas usem o cliente oficial e que o GitHub o aponte
  como segredo vazado.
- Se um dia for preciso trocar o cliente, os usuários precisam conectar de novo (o token só
  renova com o cliente que o emitiu).
