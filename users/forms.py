from django import forms
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from .models import User

class UserRegisterForm(UserCreationForm):
    email = forms.EmailField(required=True, label='邮箱')
    phone = forms.CharField(required=False, max_length=20, label='手机号')
    student_id = forms.CharField(required=False, max_length=20, label='学号')

    class Meta:
        model = User
        fields = ['username', 'email', 'phone', 'student_id', 'password1', 'password2']

class UserLoginForm(AuthenticationForm):
    class Meta:
        model = User
        fields = ['username', 'password']

class UserProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['email', 'phone', 'student_id', 'avatar', 'campus']
        widgets = {
            'avatar': forms.FileInput(attrs={'class': 'form-control'}),
        }
