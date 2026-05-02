from django import forms
from .models import Transaction, Review

class TransactionForm(forms.ModelForm):
    class Meta:
        model = Transaction
        fields = ['pickup_point', 'meet_time', 'notes']
        widgets = {
            'meet_time': forms.DateTimeInput(attrs={'type': 'datetime-local'}),
            'notes': forms.Textarea(attrs={'rows': 3}),
        }

class ReviewForm(forms.ModelForm):
    class Meta:
        model = Review
        fields = ['rating', 'content', 'is_anonymous']
        widgets = {
            'content': forms.Textarea(attrs={'rows': 4}),
        }
