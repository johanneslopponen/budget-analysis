from django import forms
from django.utils.translation import gettext_lazy as _

from .models import Account, Label, ManualEntry, SavingsGoal, Transaction


class UploadFileForm(forms.Form):
    file = forms.FileField(label=_("File"))
    account = forms.ModelChoiceField(
        queryset=Account.objects.all(),
        empty_label=_("Select Account"),
        label=_("Account"),
    )


class ManualEntryForm(forms.Form):
    date = forms.DateField(
        label=_("Date"), widget=forms.DateInput(attrs={"type": "date"})
    )
    text = forms.CharField(label=_("Text"), max_length=300)
    amount = forms.DecimalField(label=_("Amount"), max_digits=12, decimal_places=2)
    is_income = forms.BooleanField(label=_("Is Income"), required=False)
    label = forms.CharField(label=_("Label"), required=False)


class LabelForm(forms.ModelForm):
    class Meta:
        model = Label
        fields = ["name", "groups"]
        widgets = {
            "groups": forms.CheckboxSelectMultiple,
        }


class SavingsGoalForm(forms.ModelForm):
    class Meta:
        model = SavingsGoal
        fields = ["name", "target_amount", "current_amount"]


class TransactionForm(forms.ModelForm):
    class Meta:
        model = Transaction
        fields = [
            "date",
            "text",
            "type",
            "amount",
            "balance",
            "label",
            "account",
            "imported",
            "ai_description",
        ]
        widgets = {
            "date": forms.DateInput(attrs={"type": "date"}),
        }


class ManualEntryModelForm(forms.ModelForm):
    class Meta:
        model = ManualEntry
        fields = ["date", "text", "amount", "is_income", "label", "account"]
        widgets = {
            "date": forms.DateInput(attrs={"type": "date"}),
        }


class AccountForm(forms.ModelForm):
    class Meta:
        model = Account
        fields = ["name", "starting_balance", "is_main"]
        widgets = {
            "starting_balance": forms.NumberInput(),
        }
