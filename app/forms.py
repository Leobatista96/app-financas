from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django import forms


class RegistrationForm(UserCreationForm):
    email = forms.EmailField(required=True)
    first_name = forms.CharField(max_length=30, required=True)
    last_name = forms.CharField(max_length=30, required=True)
    phone_number = forms.CharField(
        max_length=15,
        required=True,
        label='Telefone',
        help_text='Digite seu número de telefone (ex: 11999999999)',
        widget=forms.TextInput(attrs={
            'placeholder': '11999999999',
            'class': 'form-control'
        })
    )

    class Meta:
        model = User
        fields = ['username', 'email', 'first_name', 'last_name',
                  'phone_number', 'password1', 'password2']

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        user.first_name = self.cleaned_data['first_name']
        user.last_name = self.cleaned_data['last_name']
        if commit:
            user.save()
            # Criar ou atualizar o profile com o telefone
            from finances.models import Profile
            profile, created = Profile.objects.get_or_create(user=user)
            profile.phone_number = self.cleaned_data['phone_number']
            profile.save()
        return user


class ProfileUpdateForm(forms.ModelForm):
    """Edição dos dados do usuário logado (User + Profile.phone_number)."""

    phone_number = forms.CharField(
        max_length=15,
        required=False,
        label='Telefone',
        help_text='Número de telefone (ex: 11999999999)',
        widget=forms.TextInput(attrs={
            'placeholder': '11999999999',
            'class': 'form-control'
        })
    )

    class Meta:
        model = User
        fields = ['username', 'first_name', 'last_name', 'email']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # first_name/last_name/email são blank=True no model; exigir como no registro
        self.fields['first_name'].required = True
        self.fields['last_name'].required = True
        self.fields['email'].required = True
        if self.instance.pk:
            profile = getattr(self.instance, 'profile', None)
            if profile is not None:
                self.initial['phone_number'] = profile.phone_number

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            from finances.models import Profile
            profile, _ = Profile.objects.get_or_create(user=user)
            profile.phone_number = self.cleaned_data['phone_number']
            profile.save()
        return user
