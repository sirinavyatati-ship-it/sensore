from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from .models import Profile, Comment


class CreateUserForm(UserCreationForm):
    """Form used by the admin to create patient and clinician accounts."""
    ROLE_CHOICES = [
        ('patient', 'Patient'),
        ('clinician', 'Clinician'),
    ]
    first_name = forms.CharField(max_length=150, required=False)
    last_name = forms.CharField(max_length=150, required=False)
    role = forms.ChoiceField(choices=ROLE_CHOICES)
    clinician = forms.ModelChoiceField(
        queryset=User.objects.filter(profile__role='clinician'),
        required=False,
        help_text='Patients only: the clinician who can view this patient.',
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('username', 'first_name', 'last_name')

    def save(self, commit=True):
        user = super().save(commit=True)
        role = self.cleaned_data['role']
        clinician = self.cleaned_data.get('clinician') if role == 'patient' else None
        Profile.objects.create(user=user, role=role, clinician=clinician)
        return user


class CommentForm(forms.ModelForm):
    """Comment box on the dashboard, linked to one pressure frame."""
    class Meta:
        model = Comment
        fields = ['text']
        widgets = {
            'text': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Describe any discomfort or note about this moment...'}),
        }