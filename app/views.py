from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm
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
    """Página Meu Perfil: dados do usuário e troca de senha na mesma view."""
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
            profile_form = ProfileUpdateForm(
                request.POST, instance=request.user)
            password_form = PasswordChangeForm(request.user)
            if profile_form.is_valid():
                profile_form.save()
                messages.success(request, 'Perfil atualizado com sucesso.')
                return redirect('profile')
        return render(request, self.template_name, context={
            'profile_form': profile_form, 'password_form': password_form})
