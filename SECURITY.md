# Segurança da Agenda Insistente

## Relatar uma vulnerabilidade

Relate privadamente ao mantenedor, Leonardo Joordan Belisário Lima da Silva.
No GitHub, use **Security → Advisories → Report a vulnerability**, se essa opção
estiver habilitada no repositório oficial. Se não houver esse canal, abra uma issue
pedindo apenas contato privado, sem publicar detalhes de exploração, tokens ou dados
pessoais.

Informe a versão (Preferências → Sobre), o sistema operacional, os passos para
reproduzir e o impacto. Não envie o seu banco de dados nem o arquivo `google_token.json`.

## O que o programa acessa

- **Rede:** só o Google (`accounts.google.com`, `oauth2.googleapis.com`,
  `www.googleapis.com`), e só com o Google Agenda conectado. Não há telemetria nem
  atualização automática.
- **Login do Google:** OAuth 2.0 para apps de desktop, com PKCE e retorno em
  `127.0.0.1` numa porta aleatória. O cliente OAuth de um app de desktop não é
  confidencial (o Google trata o "client secret" desses apps como público); a
  autorização é o token, guardado só para o usuário (0600 no Linux).
- **Permissões no Google:** ler as agendas (`calendar.readonly`) e criar/gerenciar só
  as agendas criadas pelo próprio app (`calendar.app.created`).
- **Canal local:** o app aberto atende a linha de comando por um socket local, restrito
  ao usuário (`XDG_RUNTIME_DIR` no Linux; pipe nomeado com acesso do usuário no Windows).
- **Arquivos:** banco, token, preferências e registros nas pastas do usuário (0700 no
  Linux). Os registros não levam títulos de tarefas, tokens nem e-mail.
- **Outros programas:** para "não incomodar", lê a lista de processos e o estado da
  janela ativa (`/proc` e `xprop` no Linux; `tasklist` no Windows). Não executa nada
  que venha dos dados.

## Suporte

O projeto é mantido por um desenvolvedor individual, sem SLA. As correções serão
priorizadas para a versão mais recente. Não há atualização automática: as versões são
obtidas nos releases oficiais do GitHub. Uma vulnerabilidade confirmada é documentada
no release que a corrige, sem expor dados dos usuários ou de quem a relatou.
