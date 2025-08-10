from django import forms
from .models import Product,Supplier,Category


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = "__all__"
        widgets = {
            'expiry_date': forms.DateInput(attrs={'type': 'date'}),
            'description': forms.Textarea(attrs={'rows': 3}),
        }


class SupplierForm(forms.ModelForm):
    class Meta:
        model = Supplier
        fields = ["name", "email", "phone", "website", "logo"]


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name"]
        widgets = {
            "name": forms.TextInput(attrs={
                "class": "w-full p-3 border border-gray-300 rounded-lg shadow-sm focus:ring-2 focus:ring-pink-300 transition",
                "placeholder": "Category name (e.g., Skincare, Makeup, Tools)"
            })
        }

class CSVImportForm(forms.Form):
    file = forms.FileField(
        label="CSV file",
        widget=forms.ClearableFileInput(attrs={"accept": ".csv"})
    )