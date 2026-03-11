from decimal import Decimal

from django.shortcuts import redirect, render
from django.urls import reverse

from tracker.forms import ManualEntryModelForm, TransactionForm
from tracker.models import ManualEntry, Transaction


def recalculate_account_balances(account):
    """
    Recalculate and update balances for all transactions in an account.
    This is called after adding/editing manual entries to ensure balances are current.
    """
    if not account:
        return

    # Get all transactions for this account, ordered chronologically (date ASC, id ASC)
    all_transactions = list(
        Transaction.objects.filter(account=account).order_by("date", "id")
    )

    if not all_transactions:
        return

    # Find all transactions with balances
    transactions_with_balance = [
        (idx, t) for idx, t in enumerate(all_transactions) if t.balance is not None
    ]

    if transactions_with_balance:
        transactions_to_update = []

        # Find the earliest transaction with a balance
        first_idx, first_with_balance = transactions_with_balance[0]

        # Calculate BACKWARDS from first transaction with balance
        if first_idx > 0:
            saldo = first_with_balance.balance + first_with_balance.amount
            for idx in range(first_idx - 1, -1, -1):
                t = all_transactions[idx]
                if t.balance is None:
                    t.balance = saldo
                    transactions_to_update.append(t)
                saldo = saldo - t.amount

        # Fill gaps between transactions with balances
        for i in range(len(transactions_with_balance) - 1):
            idx, t = transactions_with_balance[i]
            next_idx, next_t = transactions_with_balance[i + 1]
            saldo = t.balance
            for gap_idx in range(idx + 1, next_idx):
                gap_t = all_transactions[gap_idx]
                saldo += gap_t.amount
                if gap_t.balance is None:
                    gap_t.balance = saldo
                    transactions_to_update.append(gap_t)

        # Calculate forward from the last transaction with balance
        last_idx, last_with_balance = transactions_with_balance[-1]
        saldo = last_with_balance.balance
        for idx in range(last_idx + 1, len(all_transactions)):
            t = all_transactions[idx]
            saldo += t.amount
            if t.balance is None:
                t.balance = saldo
                transactions_to_update.append(t)

        # Bulk update
        if transactions_to_update:
            Transaction.objects.bulk_update(transactions_to_update, ["balance"])
    else:
        # No balance found, calculate from starting balance
        saldo = account.starting_balance
        transactions_to_update = []
        for t in all_transactions:
            saldo += t.amount
            if t.balance is None:
                t.balance = saldo
                transactions_to_update.append(t)

        if transactions_to_update:
            Transaction.objects.bulk_update(transactions_to_update, ["balance"])


def add_manual(request):
    if request.method == "POST":
        form = ManualEntryModelForm(request.POST)
        if form.is_valid():
            manual_entry = form.save()
            # Recalculate balances for the account
            if manual_entry.account:
                recalculate_account_balances(manual_entry.account)
            return redirect(reverse("dashboard"))
    else:
        form = ManualEntryModelForm()
    return render(request, "tracker/manual.html", {"form": form})


def edit_transaction(request, pk):
    try:
        obj = Transaction.objects.get(pk=pk)
    except Transaction.DoesNotExist:
        return redirect(reverse("dashboard"))
    if request.method == "POST":
        form = TransactionForm(request.POST, instance=obj)
        if form.is_valid():
            transaction = form.save()
            # Recalculate balances for the account if amount or date changed
            if transaction.account:
                recalculate_account_balances(transaction.account)
            return redirect(reverse("dashboard"))
    else:
        form = TransactionForm(instance=obj)
    return render(
        request, "tracker/edit_transaction.html", {"form": form, "object": obj}
    )


def edit_manual(request, pk):
    try:
        obj = ManualEntry.objects.get(pk=pk)
    except ManualEntry.DoesNotExist:
        return redirect(reverse("dashboard"))
    if request.method == "POST":
        form = ManualEntryModelForm(request.POST, instance=obj)
        if form.is_valid():
            manual_entry = form.save()
            # Recalculate balances for the account
            if manual_entry.account:
                recalculate_account_balances(manual_entry.account)
            return redirect(reverse("dashboard"))
    else:
        form = ManualEntryModelForm(instance=obj)
    return render(request, "tracker/edit_manual.html", {"form": form, "object": obj})
