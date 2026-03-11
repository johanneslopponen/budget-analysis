from django.db import models
from django.utils.translation import gettext_lazy as _


class LabelGroup(models.Model):
    name = models.CharField(_("Name"), max_length=100)

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = _("Label Group")
        verbose_name_plural = _("Label Groups")


class Label(models.Model):
    name = models.CharField(_("Name"), max_length=100)
    groups = models.ManyToManyField(LabelGroup, blank=True, verbose_name=_("Groups"))

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = _("Label")
        verbose_name_plural = _("Labels")


class Account(models.Model):
    name = models.CharField(_("Name"), max_length=200)
    starting_balance = models.DecimalField(
        _("Starting Balance"), max_digits=12, decimal_places=2, default=0
    )
    is_main = models.BooleanField(_("Is Main"), default=False)

    def __str__(self):
        return self.name

    def get_balance(self):
        from decimal import Decimal

        from django.db.models import Sum

        # avoid import cycles; import models lazily
        from .models import ManualEntry, Transaction

        # if any transaction for this account provides a non-null balance (saldo), use the most recent one
        latest_with_balance = (
            Transaction.objects.filter(account=self)
            .exclude(balance__isnull=True)
            .order_by("-date", "-id")
            .first()
        )
        if latest_with_balance and latest_with_balance.balance is not None:
            return latest_with_balance.balance

        tx_sum = Transaction.objects.filter(account=self).aggregate(s=Sum("amount"))[
            "s"
        ] or Decimal("0")
        manual_sum = ManualEntry.objects.filter(account=self).aggregate(
            s=Sum("amount")
        )["s"] or Decimal("0")
        return self.starting_balance + tx_sum + manual_sum

    class Meta:
        verbose_name = _("Account")
        verbose_name_plural = _("Accounts")


class Transaction(models.Model):
    date = models.DateField(_("Date"))
    text = models.CharField(_("Text"), max_length=300)
    type = models.CharField(_("Type"), max_length=100, blank=True)
    amount = models.DecimalField(_("Amount"), max_digits=12, decimal_places=2)
    balance = models.DecimalField(
        _("Balance"), max_digits=12, decimal_places=2, null=True, blank=True
    )
    label = models.ForeignKey(
        Label, null=True, blank=True, on_delete=models.SET_NULL, verbose_name=_("Label")
    )
    account = models.ForeignKey(
        Account,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        verbose_name=_("Account"),
    )
    imported = models.BooleanField(_("Imported"), default=True)
    ai_description = models.CharField(_("AI Description"), max_length=100, blank=True)

    def __str__(self):
        return f"{self.date} {self.text} {self.amount}"

    class Meta:
        verbose_name = _("Transaction")
        verbose_name_plural = _("Transactions")


class ManualEntry(models.Model):
    date = models.DateField(_("Date"))
    text = models.CharField(_("Text"), max_length=300)
    amount = models.DecimalField(_("Amount"), max_digits=12, decimal_places=2)
    is_income = models.BooleanField(_("Is Income"), default=False)
    balance = models.DecimalField(
        _("Balance"), max_digits=12, decimal_places=2, null=True, blank=True
    )
    label = models.ForeignKey(
        Label, null=True, blank=True, on_delete=models.SET_NULL, verbose_name=_("Label")
    )
    account = models.ForeignKey(
        Account,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        verbose_name=_("Account"),
    )

    class Meta:
        verbose_name = _("Manual Entry")
        verbose_name_plural = _("Manual Entries")


class SavingsGoal(models.Model):
    name = models.CharField(_("Name"), max_length=200)
    target_amount = models.DecimalField(
        _("Target Amount"), max_digits=12, decimal_places=2
    )
    current_amount = models.DecimalField(
        _("Current Amount"), max_digits=12, decimal_places=2, default=0
    )

    class Meta:
        verbose_name = _("Savings Goal")
        verbose_name_plural = _("Savings Goals")

    def progress_percent(self):
        if self.target_amount == 0:
            return 0
        return float(self.current_amount) / float(self.target_amount) * 100
