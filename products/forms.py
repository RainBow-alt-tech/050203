from django import forms
from .models import Product, ProductImage, ProductComment

class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ['title', 'description', 'price', 'original_price', 'category', 
                  'type', 'is_negotiable', 'is_new', 'location', 'campus']
        widgets = {
            'description': forms.Textarea(attrs={'rows': 4}),
        }

class ProductImageForm(forms.ModelForm):
    class Meta:
        model = ProductImage
        fields = ['image']

class ProductCommentForm(forms.ModelForm):
    class Meta:
        model = ProductComment
        fields = ['content', 'is_anonymous']
        widgets = {
            'content': forms.Textarea(attrs={'rows': 3, 'placeholder': '请输入评论...'}),
        }
