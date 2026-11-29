from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm, SetPasswordForm
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import TemplateView
from django.views.generic.edit import CreateView
from .forms import ProfileUpdateForm, RegistrationForm


class SignUpView(CreateView):
    form_class = RegistrationForm
    success_url = reverse_lazy('login')
    template_name = 'registration/register.html'


class LandingView(TemplateView):
    """Porta de entrada do sistema: landing page pública em /"""
    template_name = 'landing.html'


class ProfileView(LoginRequiredMixin, View):
    """Página Meu Perfil: dados do usuário e troca/criação de senha."""
    template_name = 'profile.html'

    @staticmethod
    def _password_form(user, data=None):
        """Quem tem senha utilizável altera (PasswordChangeForm); quem
        entrou com conta Google e nunca teve senha cria (SetPasswordForm)."""
        form_class = (PasswordChangeForm if user.has_usable_password()
                      else SetPasswordForm)
        return form_class(user, data)

    def get(self, request, *args, **kwargs):
        return render(request, self.template_name, context={
            'profile_form': ProfileUpdateForm(instance=request.user),
            'password_form': self._password_form(request.user)})

    def post(self, request, *args, **kwargs):
        if 'change_password' in request.POST:
            creating = not request.user.has_usable_password()
            password_form = self._password_form(request.user, request.POST)
            profile_form = ProfileUpdateForm(instance=request.user)
            if password_form.is_valid():
                password_form.save()
                update_session_auth_hash(request, password_form.user)
                if creating:
                    messages.success(request, 'Senha criada com sucesso.')
                else:
                    messages.success(request, 'Senha alterada com sucesso.')
                return redirect('profile')
        else:
            profile_form = ProfileUpdateForm(
                request.POST, instance=request.user)
            password_form = self._password_form(request.user)
            if profile_form.is_valid():
                profile_form.save()
                messages.success(request, 'Perfil atualizado com sucesso.')
                return redirect('profile')
        return render(request, self.template_name, context={
            'profile_form': profile_form, 'password_form': password_form})
