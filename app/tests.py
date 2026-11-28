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
