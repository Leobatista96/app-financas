# Página "Meu Perfil" — Design

Data: 2026-11-28 · Tamanho: mudança pequena · Estado: aprovado em conversa

## Intenção e por quê

O usuário logado não tem como ver ou editar os próprios dados: o dropdown do
navbar só oferece "Painel Administrativo" (superuser) e "Sair". Queremos uma
página **Meu Perfil** — primeiro item do dropdown — onde o usuário visualize
seus dados atuais (nome, sobrenome, username, e-mail, telefone) e possa
editá-los, **incluindo a troca de senha na mesma página** (decisão do parceiro
humano).

## Metas

- Item "Meu Perfil" no dropdown do usuário em `templates/components/header.html`,
  primeiro item da lista, com divisor antes do restante.
- Página `/profile/` (name `profile`) que mostra os dados atuais já preenchidos
  e permite salvar alterações.
- Card "Segurança" na mesma página com formulário de troca de senha
  (`PasswordChangeForm` do Django), mantendo a sessão após a troca
  (`update_session_auth_hash`).
- Visual estritamente fiel ao design system Nuvera.

## Não-metas

- Upload de foto/avatar (avatar serão as iniciais do nome).
- Verificação de e-mail ao trocar o e-mail.
- Novos campos/modelos — nenhuma migração de banco.
- Restrição de unicidade de e-mail (o projeto não impõe hoje; manter).

## Restrições

- `User` padrão do Django + `Profile` (OneToOne, `phone_number`) em
  `finances/models.py` — a página edita os campos que já existem.
- Design system: tokens `#F6F6F6` / `#0C0B07` / `#EF5F3C` / `#5E5E5E`, fonte
  Geist, kicker de seção laranja (`01 / Conta`), `figma-grid-bg`, cards
  `bg-white rounded-2xl border-[#0C0B07]/10`, botões pill escuros
  `rounded-full`, formulários com `form-control`/`form-label` do `app.css`,
  alertas via framework de `messages` (renderizados no `base.html`).
- Textos da UI em português; ícones Iconify (solar/lucide) coerentes com os
  existentes; olho de senha reutiliza `data-password-toggle` do `modern-app.js`.

## Abordagens consideradas

1. **Página única com formulário pré-preenchido (escolhida)** — uma view em
   `/profile/` usando `request.user` (sem pk, padrão Django para perfil). "Ver"
   é ler os campos preenchidos; "editar" é alterar e salvar. Uma view, uma URL,
   um template; consistente com o pedido ("uma página que visualize **e**
   permita editar") e com o padrão do projeto (`RegistrationForm` já salva
   User + Profile juntos).
2. Duas páginas (detalhe somente leitura + edição) — padrão Detail+Update
   clássico, mas duplica view/URL/template para o mesmo conteúdo. Descartada.
3. Modal no dropdown — coerente com os modais de transação/categoria do
   sistema, mas o pedido foi explícito: "página". Descartada.

Para a troca de senha **na mesma página**: uma única view (`ProfileView`)
renderiza os dois formulários e despacha o POST pelo atributo `name` do botão
submit (`update_profile` / `change_password`) — padrão Django consolidado para
múltiplos forms em uma página. Alternativa de URL separada para a senha
descartada: o pedido foi senha "na página do perfil".

## Decisões

- Código de usuário fica em `app/` (onde já vivem `SignUpView`, login, logout,
  `RegistrationForm`): view em `app/views.py`, form em `app/forms.py`,
  URL `path('profile/', name='profile')` em `app/urls.py`, template
  `templates/profile.html`, testes em `app/tests.py`.
- `ProfileUpdateForm`: ModelForm de `User` com `phone_number` extra; `__init__`
  carrega o telefone atual de `instance.profile` (quando existir); `save()` usa
  `get_or_create` para gravar o telefone em `Profile` (mesma técnica do
  `RegistrationForm`). Suporta usuários sem `Profile` (ex.: social login).
- Campos: `first_name`, `last_name`, `email`, `username` obrigatórios;
  `phone_number` opcional (o modelo tem `default=''`; não bloqueia salvar
  outras alterações).
- Avatar: quadrado com as iniciais de `first_name` + `last_name` (fallback:
  inicial do username), fundo `#EF5F3C`.
- "Membro desde": `user.date_joined` (evita o `Profile.created_at`, cujo
  `auto_now`/`auto_now_add` está invertido — não corrigir aqui, fora de escopo).
- Sucesso: mensagem via `django.contrib.messages` + redirect de volta para
  `/profile/` (post/redirect/get). Erros re-renderizam a página com os dois
  formulários, no padrão visual do `register.html`.
- Kicker da seção: `01 / Conta`.

## Deixado ao construtor

- Números/posicionamento do teste visual final (screenshot no navegador) contra
  os padrões do design system.
- Ícones Iconify específicos dentro do conjunto já usado (solar/lucide).
