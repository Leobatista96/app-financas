# Página "Meu Perfil" — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Página `/profile/` onde o usuário logado visualiza e edita seus dados (nome, sobrenome, username, e-mail, telefone) e troca a senha, acessível pelo item "Meu Perfil" no dropdown do navbar.

**Architecture:** Uma única `ProfileView` (`app/views.py`) renderiza dois formulários — `ProfileUpdateForm` (ModelForm de `User` + telefone em `Profile`) e `PasswordChangeForm` do Django — no mesmo template `templates/profile.html`, e despacha o POST pelo atributo `name` do botão submit. Sucesso usa `messages` + redirect (post/redirect/get); troca de senha mantém a sessão com `update_session_auth_hash`.

**Tech Stack:** Django 5.2 (CBVs, forms, messages), templates Django com tokens Tailwind do design system Nuvera + Bootstrap alerts, testes com `django.test.TestCase`.

**Spec:** `docs/superpowers/specs/2026-11-28-perfil-usuario-design.md`

## Global Constraints

- Python sempre via `venv/bin/python` (Python 3.12, projeto usa esse venv).
- Testes: `venv/bin/python manage.py test app -v 2` (Django test runner; sem pytest no projeto). `DJANGO_ENV` vem do `.env` via decouple.
- Nenhuma migração de banco: edita apenas campos existentes (`User` + `Profile.phone_number`).
- Design system Nuvera (tokens exatos): fundo `#F6F6F6`, texto `#0C0B07`, acento `#EF5F3C`, texto suave `#5E5E5E`; cards `bg-white border border-[#0C0B07]/10 rounded-2xl shadow-[0_2px_8px_-2px_rgba(0,0,0,0.05)]`; kicker `uppercase block text-sm text-[#EF5F3C] tracking-wide mb-4`; botões `bg-[#0C0B07] text-white rounded-full` com `<iconify-icon icon="lucide:arrow-right" class="group-hover:translate-x-1 transition-transform">`; fundo `figma-grid-bg`; inputs `form-control` + labels `form-label` do `app.css`.
- Textos da UI em português; ícones Iconify (conjuntos `solar:`/`lucide:` já usados).
- Commits pequenos por task, mensagem em inglês no estilo do histórico (`feat: ...`).

## Review Focus

1. **Usuário sem `Profile`** (ex.: social login) não deve causar 500 ao abrir/salvar o perfil — coberto por `test_form_creates_profile_when_missing` (Task 1) e pelos testes de view que usam usuário sem Profile (Task 2).
2. **Senha atual errada** deve re-renderizar com erro e não alterar a senha — coberto por `test_post_change_password_with_wrong_current_password_fails` (Task 2).
3. **Sessão deve continuar autenticada após trocar a senha** (`update_session_auth_hash`) — coberto por `test_post_change_password_keeps_session_and_redirects` (Task 2).
4. **Username duplicado** deve re-renderizar com erro de validação, sem alterar os dados — coberto por `test_post_update_profile_with_duplicated_username_fails` (Task 2).
5. **Campos obrigatórios vazios** (`first_name`/`last_name`/`email`) devem falhar validação; telefone é opcional — coberto por `test_phone_optional_and_names_required` (Task 1).

---

### Task 1: `ProfileUpdateForm`

**Files:**
- Modify: `app/forms.py` (adiciona classe ao final)
- Create: `app/tests.py`

**Interfaces:**
- Consumes: `finances.models.Profile` (`user` OneToOne, `phone_number` max_length=15), `django.contrib.auth.models.User`.
- Produces: `class ProfileUpdateForm(forms.ModelForm)` — `Meta.model = User`, `Meta.fields = ['username', 'first_name', 'last_name', 'email']`; campo extra `phone_number` (`max_length=15`, `required=False`, label "Telefone", help_text 'Número de telefone (ex: 11999999999)', widget TextInput com `placeholder='11999999999'` e `class='form-control'`); `__init__` torna `first_name`, `last_name` e `email` obrigatórios e, quando `instance.pk` existe, carrega `initial['phone_number']` de `instance.profile` (via `getattr(self.instance, 'profile', None)` — OneToOne reverso lança `AttributeError` quando ausente); `save(commit=True)` grava `User` e depois `Profile.objects.get_or_create(user=user)` com o telefone (mesma técnica do `RegistrationForm`).

- [ ] **Step 1: Write the failing test** — criar `app/tests.py`:

```python
from django.contrib.auth.models import User
from django.test import TestCase

from app.forms import ProfileUpdateForm
from finances.models import Profile


class ProfileUpdateFormTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='leo', email='leo@example.com',
            first_name='Leo', last_name='Batista', password='senha-antiga123')

    def test_form_saves_user_fields_and_profile_phone(self):
        form = ProfileUpdateForm(instance=self.user, data={
            'username': 'leo2', 'email': 'novo@example.com',
            'first_name': 'Leonardo', 'last_name': 'Batista Silva',
            'phone_number': '11988887777'})
        self.assertTrue(form.is_valid(), form.errors)
        user = form.save()
        self.assertEqual(user.username, 'leo2')
        self.assertEqual(user.email, 'novo@example.com')
        self.assertEqual(user.first_name, 'Leonardo')
        self.assertEqual(user.last_name, 'Batista Silva')
        self.assertEqual(user.profile.phone_number, '11988887777')

    def test_form_creates_profile_when_missing(self):
        self.assertFalse(Profile.objects.filter(user=self.user).exists())
        form = ProfileUpdateForm(instance=self.user, data={
            'username': 'leo', 'email': 'leo@example.com',
            'first_name': 'Leo', 'last_name': 'Batista', 'phone_number': ''})
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        self.assertEqual(Profile.objects.get(user=self.user).phone_number, '')

    def test_initial_phone_from_profile(self):
        Profile.objects.create(user=self.user, phone_number='11999999999')
        form = ProfileUpdateForm(instance=self.user)
        self.assertEqual(form.initial['phone_number'], '11999999999')

    def test_phone_optional_and_names_required(self):
        form = ProfileUpdateForm(instance=self.user, data={
            'username': 'leo', 'email': 'leo@example.com',
            'first_name': '', 'last_name': '', 'phone_number': ''})
        self.assertFalse(form.is_valid())
        self.assertIn('first_name', form.errors)
        self.assertIn('last_name', form.errors)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `venv/bin/python manage.py test app.tests.ProfileUpdateFormTest -v 2`
Expected: FAIL/ERROR com `ImportError: cannot import name 'ProfileUpdateForm'`

- [ ] **Step 3: Implement `ProfileUpdateForm` em `app/forms.py`**

ModelForm conforme o bloco Interfaces. Observação: `first_name`/`last_name`/`email` são `blank=True` no model, então a exigência vem de `__init__` (`self.fields['first_name'].required = True` etc.), como o `RegistrationForm` já faz declarando-os.

- [ ] **Step 4: Run test to verify it passes**

Run: `venv/bin/python manage.py test app.tests.ProfileUpdateFormTest -v 2`
Expected: OK (4 tests)

- [ ] **Step 5: Commit**

```bash
git add app/forms.py app/tests.py
git commit -m "feat: add ProfileUpdateForm for user profile editing"
```

---

### Task 2: `ProfileView` + URL `/profile/`

**Files:**
- Modify: `app/views.py`
- Modify: `app/urls.py` (novo `path` antes do include de `finances.urls`)
- Create: `templates/profile.html` (stub mínimo; Task 3 substitui pelo design real)
- Modify: `app/tests.py` (nova classe `ProfileViewTest`)

**Interfaces:**
- Consumes: `ProfileUpdateForm` (Task 1); `django.contrib.auth.forms.PasswordChangeForm`; `django.contrib.auth.views` não é usado.
- Produces:
  - URL: `path('profile/', ProfileView.as_view(), name='profile')` em `app/urls.py`.
  - `class ProfileView(LoginRequiredMixin, View)`, `template_name = 'profile.html'`, contexto `{'profile_form': <ProfileUpdateForm>, 'password_form': <PasswordChangeForm>}`.
  - **Nomes dos submits (contrato com Task 3):** o form de dados usa `<button type="submit" name="update_profile">`; o de senha usa `<button type="submit" name="change_password">`.
  - POST: se `'change_password' in request.POST` → valida `PasswordChangeForm(request.user, request.POST)`; senão → valida `ProfileUpdateForm(request.POST, instance=request.user)`. Form inválido → re-renderiza a página com ambos os forms (o não-postado volta vazio/pré-preenchido). Válido → `messages.success` + `redirect('profile')`. Senha válida → `password_form.save()` e depois `update_session_auth_hash(request, password_form.user)`.

- [ ] **Step 1: Write the failing tests** — adicionar a `app/tests.py` (imports: `from django.contrib.auth import authenticate` se precisar, `reverse`):

```python
class ProfileViewTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='leo', email='leo@example.com',
            first_name='Leo', last_name='Batista', password='senha-antiga123')
        self.client.login(username='leo', password='senha-antiga123')

    def test_redirects_anonymous_to_login(self):
        self.client.logout()
        response = self.client.get('/profile/')
        self.assertRedirects(response, '/login/?next=/profile/')

    def test_get_renders_both_forms_prefilled(self):
        Profile.objects.create(user=self.user, phone_number='11999999999')
        response = self.client.get('/profile/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="phone_number"')
        self.assertContains(response, 'value="11999999999"')
        self.assertContains(response, 'name="old_password"')
        self.assertContains(response, 'value="leo@example.com"')

    def test_post_update_profile_saves_and_redirects(self):
        response = self.client.post('/profile/', {
            'update_profile': 'x', 'username': 'leo',
            'email': 'novo@example.com', 'first_name': 'Leonardo',
            'last_name': 'Batista', 'phone_number': '11988887777'})
        self.assertRedirects(response, '/profile/')
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, 'novo@example.com')
        self.assertEqual(self.user.profile.phone_number, '11988887777')

    def test_post_update_profile_with_duplicated_username_fails(self):
        User.objects.create_user(username='taken', password='outra-senha-123')
        response = self.client.post('/profile/', {
            'update_profile': 'x', 'username': 'taken',
            'email': 'leo@example.com', 'first_name': 'Leo',
            'last_name': 'Batista', 'phone_number': ''})
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, 'leo')

    def test_post_change_password_with_wrong_current_password_fails(self):
        response = self.client.post('/profile/', {
            'change_password': 'x', 'old_password': 'errada',
            'new_password1': 'nova-senha-123', 'new_password2': 'nova-senha-123'})
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('senha-antiga123'))

    def test_post_change_password_keeps_session_and_redirects(self):
        response = self.client.post('/profile/', {
            'change_password': 'x', 'old_password': 'senha-antiga123',
            'new_password1': 'nova-senha-123', 'new_password2': 'nova-senha-123'})
        self.assertRedirects(response, '/profile/')
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('nova-senha-123'))
        # update_session_auth_hash mantém a sessão autenticada
        response = self.client.get('/profile/')
        self.assertEqual(response.status_code, 200)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `venv/bin/python manage.py test app.tests.ProfileViewTest -v 2`
Expected: FAIL com `ImportError`/`AttributeError` (view e URL ainda não existem)

- [ ] **Step 3: Implementar view, URL e stub de template**

`app/views.py` (esqueleto exato do despacho):

```python
class ProfileView(LoginRequiredMixin, View):
    template_name = 'profile.html'

    def get(self, request, *args, **kwargs):
        return render(request, self.template_name, context={
            'profile_form': ProfileUpdateForm(instance=request.user),
            'password_form': PasswordChangeForm(request.user)})

    def post(self, request, *args, **kwargs):
        if 'change_password' in request.POST:
            password_form = PasswordChangeForm(request.user, request.POST)
            profile_form = ProfileUpdateForm(instance=request.user)
            if password_form.is_valid():
                password_form.save()
                update_session_auth_hash(request, password_form.user)
                messages.success(request, 'Senha alterada com sucesso.')
                return redirect('profile')
        else:
            profile_form = ProfileUpdateForm(request.POST, instance=request.user)
            password_form = PasswordChangeForm(request.user)
            if profile_form.is_valid():
                profile_form.save()
                messages.success(request, 'Perfil atualizado com sucesso.')
                return redirect('profile')
        return render(request, self.template_name, context={
            'profile_form': profile_form, 'password_form': password_form})
```

Imports necessários: `View` e `render` (`django.views`, `django.shortcuts`), `redirect` (`django.shortcuts`), `messages` (`django.contrib`), `PasswordChangeForm` (`django.contrib.auth.forms`), `update_session_auth_hash` (`django.contrib.auth`).

`app/urls.py`: importar `ProfileView` de `.views` e adicionar `path('profile/', ProfileView.as_view(), name='profile')`.

Stub `templates/profile.html` (só o suficiente para os testes de Task 2; Task 3 substitui):

```html
{% extends 'base.html' %}
{% block content %}
<form method="post">{% csrf_token %}
  {{ profile_form.as_p }}
  <button type="submit" name="update_profile">Salvar</button>
</form>
<form method="post">{% csrf_token %}
  {{ password_form.as_p }}
  <button type="submit" name="change_password">Alterar senha</button>
</form>
{% endblock %}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `venv/bin/python manage.py test app.tests -v 2`
Expected: OK (Task 1 + Task 2, 10 tests)

- [ ] **Step 5: Commit**

```bash
git add app/views.py app/urls.py app/tests.py templates/profile.html
git commit -m "feat: add ProfileView with profile and password change handling"
```

---

### Task 3: Template final (design system) + item no dropdown do navbar

**Files:**
- Modify: `templates/profile.html` (substitui o stub pelo design real)
- Modify: `templates/components/header.html` (primeiro item do dropdown)
- Modify: `app/tests.py` (nova classe `ProfileTemplateTest`)

**Interfaces:**
- Consumes: URL name `profile` (Task 2); contexto `profile_form`/`password_form` (Task 2); submit names `update_profile`/`change_password` (contrato da Task 2); `data-password-toggle` de `static/js/modern-app.js` (botão do olho recebe o id do input no atributo).
- Produces: página `/profile/` final, pronta para uso.

- [ ] **Step 1: Write the failing tests** — adicionar a `app/tests.py`:

```python
class ProfileTemplateTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='leo', email='leo@example.com',
            first_name='Leo', last_name='Batista', password='senha-antiga123')
        self.client.login(username='leo', password='senha-antiga123')

    def test_profile_page_follows_design_system_patterns(self):
        response = self.client.get('/profile/')
        self.assertContains(response, 'Meu Perfil')
        self.assertContains(response, '01 / Conta')
        self.assertContains(response, 'figma-grid-bg')
        self.assertContains(response, 'name="update_profile"')
        self.assertContains(response, 'name="change_password"')
        self.assertContains(response, 'data-password-toggle')
        self.assertContains(response, 'Membro desde')

    def test_navbar_dropdown_links_to_profile(self):
        response = self.client.get('/dashboard/')
        self.assertContains(response, 'href="/profile/"')
        self.assertContains(response, 'Meu Perfil')
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `venv/bin/python manage.py test app.tests.ProfileTemplateTest -v 2`
Expected: FAIL em `test_profile_page_follows_design_system_patterns` (stub não tem os padrões) e possivelmente em `test_navbar_dropdown_links_to_profile` (item inexistente)

- [ ] **Step 3: Implementar o template `templates/profile.html` e o item do dropdown**

Estrutura da página (classes exatas em Global Constraints):
- `{% extends 'base.html' %}` + `{% block content %}`; container `max-w-[1400px] mx-auto px-6 pt-12 pb-24 relative` com `figma-grid-bg` absoluto atrás (como `dashboard.html`).
- Cabeçalho padrão: kicker `01 / Conta`, `<h1>Meu Perfil</h1>`, subtítulo "Visualize e atualize seus dados pessoais" em `text-[#5E5E5E]`.
- Card de identidade: quadrado `#EF5F3C` com as iniciais `{{ user.first_name|slice:":1" }}{{ user.last_name|slice:":1" }}` (fallback `{% if %}` para `{{ user.username|slice:":1" }}`), nome completo, `@{{ user.username }}` e "Membro desde {{ user.date_joined|date:'d/m/Y' }}".
- Card "Dados pessoais": `<form method="post">` + `{% csrf_token %}`, erros no padrão do `register.html` (alerta Bootstrap com ícone `solar:danger-triangle-linear` listando `profile_form.errors`), campos renderizados manualmente com `form-label`/`form-control` (username, first_name + last_name em grid 2 colunas, email tipo email, phone_number tipo tel com help_text), submit `<button type="submit" name="update_profile" class="px-8 py-4 bg-[#0C0B07] text-white rounded-full ...">Salvar alterações <iconify-icon icon="lucide:arrow-right" class="group-hover:translate-x-1 transition-transform"></iconify-icon></button>`.
- Card "Segurança": mesmo padrão de erros para `password_form`, campos `old_password`, `new_password1`, `new_password2` (todos tipo password, cada um com botão do olho `data-password-toggle="<id do campo>"` no padrão do `register.html`), submit `name="change_password"` com mesmo estilo de pill escuro.
- Nenhum JS novo: olho de senha, reveals e alertas já vêm de `modern-app.js`/`main.js`/`base.html`.

`templates/components/header.html`: dentro do `<ul class="dropdown-menu...">`, como primeiro item, antes do bloco `{% if user.is_superuser %}`:

```html
<li>
  <a class="dropdown-item" href="{% url 'profile' %}">
    <iconify-icon icon="solar:user-circle-linear"></iconify-icon>Meu Perfil
  </a>
</li>
<li><hr class="dropdown-divider" /></li>
```

- [ ] **Step 4: Run all tests to verify they pass**

Run: `venv/bin/python manage.py test app -v 2`
Expected: OK (12 tests, incl. Task 1 + Task 2)

- [ ] **Step 5: Verificação visual no navegador**

1. Criar usuário local: `venv/bin/python manage.py shell -c "from django.contrib.auth.models import User; User.objects.filter(username='leo').exists() or User.objects.create_user(username='leo', email='leo@example.com', first_name='Leo', last_name='Batista', password='senha-antiga123')"`
2. `venv/bin/python manage.py runserver` (background) e, com agent-browser: logar em `/login/`, navegar ao dropdown do navbar → "Meu Perfil", screenshot de `/profile/`.
Expected: página com kicker laranja `01 / Conta`, grid de fundo, cards brancos arredondados, avatar com iniciais, pills escuros; dropdown com "Meu Perfil" primeiro; troca de senha e salvar dados mostram o alerta verde de sucesso.

- [ ] **Step 6: Commit**

```bash
git add templates/profile.html templates/components/header.html app/tests.py
git commit -m "feat: add profile page template and navbar dropdown item"
```
