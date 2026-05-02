from django import forms
from .models import Report

class ReportForm(forms.ModelForm):
    class Meta:
        model = Report
        fields = ['type', 'reason', 'description', 'evidence']
        widgets = {
            'description': forms.Textarea(attrs={'rows': 4}),
        }
