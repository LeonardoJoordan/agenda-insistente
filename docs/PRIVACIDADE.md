---
title: Política de privacidade · Agenda Insistente
---

# Política de privacidade da Agenda Insistente

Última atualização: 12 de dezembro de 2026 (versão 1.0.0-beta.1).

A Agenda Insistente é um programa de desktop, de código aberto, mantido por Leonardo Joordan
Belisário Lima da Silva. Não há servidor do projeto: o programa não coleta, não recebe e não
guarda dados dos usuários em lugar nenhum além do próprio computador de quem o usa e, se a
pessoa quiser, da conta Google dela.

## Dados guardados no seu computador

- Tarefas, repetições, preferências e a cópia local dos eventos das agendas do Google que você
  escolheu mostrar, num banco SQLite na pasta de dados do seu usuário.
- A autorização do Google (token), num arquivo legível só pelo seu usuário.
- Registros de funcionamento e de erros, sem títulos de tarefas, tokens nem e-mail.

Nada disso é enviado ao autor nem a terceiros. Para apagar tudo, desconecte o Google (isso
revoga a autorização) e apague as pastas listadas no README.

## Google Agenda (opcional)

Só quando você conecta a sua conta, o programa usa a API do Google Agenda, diretamente do seu
computador, para:

- **ler** as agendas da conta e os eventos das que você escolher (escopo
  `calendar.readonly`), e mostrá-los na agenda;
- **criar e manter** uma agenda chamada "Agenda Insistente" na sua conta, com as suas
  tarefas (texto, horário, local e detalhes), para que elas apareçam nos seus outros computadores e no celular (escopo
  `calendar.app.created`, que só dá acesso às agendas criadas pelo próprio programa).

Os dados do Google ficam no seu computador e na sua conta Google. Eles não são vendidos, não
são compartilhados com ninguém, não são usados para publicidade nem para treinar modelos de
IA, e não são transferidos para fora da sua máquina, a não ser para o próprio Google.

O uso de informações recebidas das APIs do Google segue a
[Política de dados do usuário dos serviços de API do Google](https://developers.google.com/terms/api-services-user-data-policy),
incluindo os requisitos de uso limitado.

Você pode revogar o acesso a qualquer momento: em "Desconectar", nas preferências da agenda,
ou em <https://myaccount.google.com/permissions>.

## Contato

Dúvidas sobre privacidade: abra uma issue em
<https://github.com/LeonardoJoordan/agenda-insistente/issues>, ou use o contato privado descrito
no arquivo SECURITY.md do repositório.

[Página inicial da Agenda Insistente](index.html)
