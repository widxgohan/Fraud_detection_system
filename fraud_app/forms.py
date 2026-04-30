"""
Django Forms for Fraud Detection Application.
"""

from django import forms
from .models import FraudCase, Transaction


class DatasetUploadForm(forms.Form):
    """Form for uploading datasets."""
    file = forms.FileField(
        label='Upload CSV Dataset',
        required=False,
        widget=forms.FileInput(attrs={
            'class': 'form-control',
            'accept': '.csv',
        })
    )
    use_sample_data = forms.BooleanField(
        label='Use sample data (no upload needed)',
        required=False,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'})
    )


class TransactionPredictionForm(forms.Form):
    """Form for manual transaction prediction."""
    amount = forms.FloatField(
        label='Transaction Amount',
        min_value=0,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'e.g., 150.00'})
    )
    time = forms.IntegerField(
        label='Hour of Day (0-23)',
        min_value=0, max_value=23,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'e.g., 14'})
    )
    day_of_week = forms.IntegerField(
        label='Day of Week (0=Mon, 6=Sun)',
        min_value=0, max_value=6,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'e.g., 2'})
    )
    transaction_type = forms.ChoiceField(
        label='Transaction Type',
        choices=[
            ('purchase', 'Purchase'),
            ('transfer', 'Transfer'),
            ('withdrawal', 'Withdrawal'),
            ('payment', 'Payment'),
        ],
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    merchant_category = forms.ChoiceField(
        label='Merchant Category',
        choices=[
            ('retail', 'Retail'),
            ('online', 'Online'),
            ('restaurant', 'Restaurant'),
            ('travel', 'Travel'),
            ('groceries', 'Groceries'),
        ],
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    location_risk = forms.ChoiceField(
        label='Location Risk',
        choices=[
            ('low', 'Low Risk'),
            ('medium', 'Medium Risk'),
            ('high', 'High Risk'),
        ],
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    device_type = forms.ChoiceField(
        label='Device Type',
        choices=[
            ('mobile', 'Mobile'),
            ('desktop', 'Desktop'),
            ('tablet', 'Tablet'),
        ],
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    account_age_days = forms.IntegerField(
        label='Account Age (days)',
        min_value=1,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'e.g., 365'})
    )
    transaction_frequency = forms.IntegerField(
        label='Transaction Frequency (per month)',
        min_value=1,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'e.g., 10'})
    )
    avg_transaction_amount = forms.FloatField(
        label='Average Transaction Amount',
        min_value=0,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'e.g., 100.00'})
    )
    distance_from_home = forms.FloatField(
        label='Distance from Home (km)',
        min_value=0,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'e.g., 25.0'})
    )
    is_foreign_transaction = forms.ChoiceField(
        label='Foreign Transaction',
        choices=[(0, 'No'), (1, 'Yes')],
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    is_night_transaction = forms.ChoiceField(
        label='Night Transaction (10PM-6AM)',
        choices=[(0, 'No'), (1, 'Yes')],
        widget=forms.Select(attrs={'class': 'form-select'})
    )


class CaseCreateForm(forms.ModelForm):
    """Form for creating a fraud case."""
    class Meta:
        model = FraudCase
        fields = ['title', 'description', 'priority']
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Case title'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'placeholder': 'Describe the case...'}),
            'priority': forms.Select(attrs={'class': 'form-select'}),
        }


class TransactionActionForm(forms.Form):
    """Form for taking action on a transaction."""
    transaction_id = forms.CharField(widget=forms.HiddenInput())
    action = forms.ChoiceField(
        choices=[
            ('approve', 'Approve'),
            ('reject', 'Reject'),
            ('investigate', 'Investigate'),
        ],
        widget=forms.HiddenInput()
    )