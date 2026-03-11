from django.contrib import messages
from django.shortcuts import redirect, render
from django.urls import reverse

from tracker.forms import AccountForm
from tracker.models import Account, ManualEntry, Transaction


def accounts_list(request):
    accounts = Account.objects.all()
    return render(request, "tracker/accounts.html", {"accounts": accounts})


def add_account(request):
    if request.method == "POST":
        form = AccountForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect(reverse("accounts_list"))
    else:
        form = AccountForm()
    return render(request, "tracker/add_account.html", {"form": form})


def edit_account(request, pk):
    try:
        acc = Account.objects.get(pk=pk)
    except Account.DoesNotExist:
        return redirect(reverse("accounts_list"))
    if request.method == "POST":
        form = AccountForm(request.POST, instance=acc)
        if form.is_valid():
            form.save()
            return redirect(reverse("accounts_list"))
    else:
        form = AccountForm(instance=acc)
    return render(request, "tracker/edit_account.html", {"form": form, "object": acc})


def delete_account(request, pk):
    try:
        acc = Account.objects.get(pk=pk)
    except Account.DoesNotExist:
        return redirect(reverse("accounts_list"))
    if request.method == "POST":
        if acc.is_main:
            messages.error(
                request,
                "Cannot delete the main account. Please set another account as main first.",
            )
            return redirect(reverse("accounts_list"))
        transaction_count = Transaction.objects.filter(account=acc).count()
        manual_count = ManualEntry.objects.filter(account=acc).count()
        acc.delete()
        messages.success(
            request,
            f'Account "{acc.name}" deleted. {transaction_count} transactions and {manual_count} manual entries are now unassigned from any account.',
        )
        return redirect(reverse("accounts_list"))
    transaction_count = Transaction.objects.filter(account=acc).count()
    manual_count = ManualEntry.objects.filter(account=acc).count()
    return render(
        request,
        "tracker/delete_account.html",
        {
            "account": acc,
            "transaction_count": transaction_count,
            "manual_count": manual_count,
        },
    )
