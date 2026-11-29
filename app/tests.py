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
        # consulta direta ao banco: o cache da relação reversa (user.profile)
        # fica obsoleto em processo após o save do form
        self.assertEqual(
            Profile.objects.get(user=self.user).phone_number, '11988887777')

    def test_form_creates_profile_when_missing(self):
        # o signal post_save de finances/signals.py cria o Profile do usuário;
        # removemos para exercitar o get_or_create defensivo do form
        Profile.objects.get(user=self.user).delete()
        form = ProfileUpdateForm(instance=self.user, data={
            'username': 'leo', 'email': 'leo@example.com',
            'first_name': 'Leo', 'last_name': 'Batista', 'phone_number': ''})
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        self.assertEqual(Profile.objects.get(user=self.user).phone_number, '')

    def test_initial_phone_from_profile(self):
        profile = Profile.objects.get(user=self.user)
        profile.phone_number = '11999999999'
        profile.save()
        # instância recarregada do banco, como request.user em cada request:
        # o cache reverso populado pelo signal não deve interferir
        fresh_user = User.objects.get(pk=self.user.pk)
        form = ProfileUpdateForm(instance=fresh_user)
        self.assertEqual(form.initial['phone_number'], '11999999999')

    def test_phone_optional_and_names_required(self):
        form = ProfileUpdateForm(instance=self.user, data={
            'username': 'leo', 'email': 'leo@example.com',
            'first_name': '', 'last_name': '', 'phone_number': ''})
        self.assertFalse(form.is_valid())
        self.assertIn('first_name', form.errors)
        self.assertIn('last_name', form.errors)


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
        # signal post_save garante Profile existente (ruling Task 1)
        profile = Profile.objects.get(user=self.user)
        profile.phone_number = '11999999999'
        profile.save()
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
        # asserção via banco (ruling Task 1: cache reverso obsoleto em processo)
        self.assertEqual(
            Profile.objects.get(user=self.user).phone_number, '11988887777')

    def test_post_update_profile_with_duplicated_username_fails(self):
        User.objects.create_user(username='taken', password='outra-senha-123')
        response = self.client.post('/profile/', {
            'update_profile': 'x', 'username': 'taken',
            'email': 'leo@example.com', 'first_name': 'Leo',
            'last_name': 'Batista', 'phone_number': ''})
        self.assertEqual(response.status_code, 200)
        # o erro de validação precisa aparecer na página, não ser silencioso
        self.assertContains(
            response, 'Um usuário com este nome de usuário já existe.')
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, 'leo')

    def test_get_renders_when_profile_missing(self):
        # signal cria Profile no cadastro; se o registro sumir, a página
        # continua abrindo (get_or_create defensivo do form)
        Profile.objects.get(user=self.user).delete()
        response = self.client.get('/profile/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="phone_number"')

    def test_post_change_password_with_wrong_current_password_fails(self):
        response = self.client.post('/profile/', {
            'change_password': 'x', 'old_password': 'errada',
            'new_password1': 'nova-senha-123', 'new_password2': 'nova-senha-123'})
        self.assertEqual(response.status_code, 200)
        # a mensagem de erro do Django precisa estar visível na re-renderização
        self.assertContains(
            response,
            'A senha antiga foi digitada incorretamente. Por favor, '
            'informe-a novamente.')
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


class ProfileSetPasswordTest(TestCase):
    """Usuário sem senha utilizável (ex.: login com conta Google)."""

    def setUp(self):
        self.user = User.objects.create_user(
            username='google-user', email='g@example.com',
            first_name='Goo', last_name='Gle')
        self.user.set_unusable_password()
        self.user.save()
        self.client.force_login(self.user)

    def test_get_shows_create_password_without_current_password_field(self):
        response = self.client.get('/profile/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Criar senha')
        self.assertContains(response, 'conta Google')
        self.assertNotContains(response, 'name="old_password"')

    def test_post_creates_password_and_keeps_session(self):
        response = self.client.post('/profile/', {
            'change_password': 'x',
            'new_password1': 'nova-senha-123',
            'new_password2': 'nova-senha-123'})
        self.assertRedirects(response, '/profile/')
        self.user.refresh_from_db()
        self.assertTrue(self.user.has_usable_password())
        self.assertTrue(self.user.check_password('nova-senha-123'))
        # sessão continua autenticada e o card volta ao modo alterar senha
        response = self.client.get('/profile/')
        self.assertContains(response, 'name="old_password"')
        self.assertContains(response, 'Alterar senha')

    def test_post_with_mismatched_passwords_fails_visibly(self):
        response = self.client.post('/profile/', {
            'change_password': 'x',
            'new_password1': 'nova-senha-123',
            'new_password2': 'diferente-123'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response, 'Os dois campos de senha não correspondem.')
        # no modo "criar senha" não há campo de senha atual: nenhum erro
        # de campo obrigatório pode aparecer além do mismatch
        self.assertNotContains(response, 'Este campo é obrigatório.')
        self.user.refresh_from_db()
        self.assertFalse(self.user.has_usable_password())
