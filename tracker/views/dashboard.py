import csv
import io
import logging
from collections import defaultdict
from datetime import datetime
from decimal import Decimal

from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.shortcuts import redirect, render
from django.urls import reverse

from tracker.forms import UploadFileForm
from tracker.gemini_labeler import generate_ai_descriptions, label_transactions
from tracker.models import (Account, Label, LabelGroup, ManualEntry,
                            SavingsGoal, Transaction)

from .utils import parse_amount


def upload_csv(request):
    # Ensure there is at least one account for selection
    if not Account.objects.exists():
        Account.objects.get_or_create(name="Default")
    if request.method == "POST":
        form = UploadFileForm(request.POST, request.FILES)
        if form.is_valid():
            selected_account = form.cleaned_data["account"]
            f = request.FILES["file"]
            raw = f.read()
            data = None
            for encoding in ["utf-8", "utf-16", "utf-16-le", "utf-16-be", "latin-1"]:
                try:
                    data = raw.decode(encoding)
                    break
                except Exception:
                    continue
            if data is None:
                data = raw.decode("latin-1", errors="ignore")
            data = data.lstrip("\ufeff")
            delimiter = ","
            try:
                sample = "\n".join(data.splitlines()[:5])
                if sample.count(";") > sample.count(","):
                    delimiter = ";"
            except:
                pass
            reader = csv.reader(io.StringIO(data), delimiter=delimiter)
            rows = list(reader)
            if not rows:
                return redirect(reverse("dashboard"))
            headers = [h.strip() for h in rows[0]]
            idx = {}
            for i, h in enumerate(headers):
                hn = h.lower()
                if "datum" in hn or "date" in hn or "startdatum" in hn:
                    idx["date"] = i
                elif (
                    "text" in hn
                    or "description" in hn
                    or "beskriv" in hn
                    or "produkt" in hn
                ):
                    idx["text"] = i
                elif "typ" in hn or "type" in hn:
                    idx["type"] = i
                elif "belopp" in hn or "amount" in hn:
                    idx["amount"] = i
                elif "saldo" in hn or "balance" in hn:
                    idx["balance"] = i
                elif "avgift" in hn or "fee" in hn:
                    idx["fee"] = i
            logging.info(f"Detected delimiter: {delimiter}")
            logging.info(f"Headers: {headers}")
            logging.info(f"Column mapping: {idx}")
            created = 0
            saldo_candidates = []
            # Reverse rows so last row (earliest transaction) gets lowest ID
            data_rows = rows[1:]
            data_rows.reverse()
            for row_index, row in enumerate(data_rows):
                if len(row) < len(headers):
                    row += [""] * (len(headers) - len(row))
                if row_index < 3:
                    logging.info(f"Row {row_index}: {row}")
                date_str = row[idx.get("date", 0)].strip() if row else ""
                logging.info(f"Row {row_index}: date_str='{date_str}'")
                date = None
                for fmt in (
                    "%Y-%m-%d %H:%M:%S",
                    "%Y-%m-%dT%H:%M:%S",
                    "%Y-%m-%d",
                    "%d-%m-%Y",
                    "%d/%m/%Y",
                ):
                    try:
                        if date_str:
                            if " " in date_str or "T" in date_str:
                                date = datetime.strptime(date_str, fmt).date()
                            else:
                                date = datetime.strptime(date_str, fmt).date()
                            logging.info(f"Parsed date: {date} using format {fmt}")
                            break
                    except Exception:
                        continue
                if date is None:
                    logging.info(
                        f"Skipping row {row_index}: could not parse date '{date_str}'"
                    )
                    continue
                text = row[idx.get("text", 1)].strip()
                typ = row[idx.get("type", 2)].strip()
                amount_str = row[idx.get("amount", 3)].strip()
                balance_str = (
                    row[idx.get("balance", 4)].strip()
                    if "balance" in idx and len(row) > idx["balance"]
                    else ""
                )
                fee_str = (
                    row[idx.get("fee", -1)].strip()
                    if "fee" in idx and len(row) > idx["fee"]
                    else ""
                )
                logging.info(
                    f"Row {row_index}: text='{text}', typ='{typ}', amount_str='{amount_str}', balance_str='{balance_str}', fee_str='{fee_str}'"
                )
                amount = parse_amount(amount_str)
                fee = parse_amount(fee_str) if fee_str else Decimal("0")
                balance = parse_amount(balance_str)
                logging.info(
                    f"Parsed amounts: amount={amount}, fee={fee}, balance={balance}"
                )
                total_amount = amount + fee if amount is not None else fee
                if total_amount == 0:
                    logging.info(f"Skipping row {row_index}: total amount is 0")
                    continue
                if fee != 0:
                    text = f"{text} (fee: {fee})"
                logging.info(
                    f"Creating transaction: date={date}, text={text}, type={typ}, amount={total_amount}, balance={balance}"
                )
                Transaction.objects.create(
                    date=date,
                    text=text,
                    type=typ,
                    amount=total_amount,
                    balance=balance,
                    account=selected_account,
                    imported=True,
                )
                created += 1
                if balance is not None:
                    saldo_candidates.append((row_index, date, balance))
            if saldo_candidates:
                dated = [c for c in saldo_candidates if c[1] is not None]
                if dated:
                    latest_date = max(c[1] for c in dated)
                    candidates_on_latest = [c for c in dated if c[1] == latest_date]
                    chosen = min(candidates_on_latest, key=lambda c: c[0])
                else:
                    chosen = min(saldo_candidates, key=lambda c: c[0])
                chosen_balance = chosen[2]
                selected_account.starting_balance = chosen_balance
                selected_account.save()
            return redirect(reverse("dashboard"))
    else:
        form = UploadFileForm()
    return render(request, "tracker/upload.html", {"form": form})


def dashboard(request):
    selected_account_id = request.GET.get("account")
    selected_account = None
    if selected_account_id:
        try:
            selected_account = Account.objects.get(id=selected_account_id)
        except Account.DoesNotExist:
            selected_account = None
    search_query = request.GET.get("search", "").strip()
    # After CSV reverse: lower ID = newer transaction, higher ID = older transaction
    # Order by ID ascending to show newest first
    transactions_qs = Transaction.objects.select_related("account", "label").order_by(
        "id"
    )
    # Order manual entries by ID descending (higher ID = newer)
    manual_qs = ManualEntry.objects.select_related("account", "label").order_by("-id")
    if selected_account:
        transactions_qs = transactions_qs.filter(account=selected_account)
        manual_qs = manual_qs.filter(account=selected_account)
    if search_query:
        q_filter = (
            Q(text__icontains=search_query)
            | Q(label__name__icontains=search_query)
            | Q(type__icontains=search_query)
            | Q(ai_description__icontains=search_query)
        )
        try:
            amount_val = Decimal(search_query)
            q_filter |= Q(amount=amount_val)
        except:
            pass
        transactions_qs = transactions_qs.filter(q_filter)
        manual_q_filter = Q(text__icontains=search_query) | Q(
            label__name__icontains=search_query
        )
        try:
            amount_val = Decimal(search_query)
            manual_q_filter |= Q(amount=amount_val)
        except:
            pass
        manual_qs = manual_qs.filter(manual_q_filter)
    transactions = list(transactions_qs.all())
    manual = list(manual_qs.all())

    # --- Calculate running saldo for transactions and manual entries and update database ---
    # Run for selected account, or for all accounts if none selected
    accounts_to_process = (
        [selected_account] if selected_account else list(Account.objects.all())
    )

    for account in accounts_to_process:
        # Build combined chronological list (oldest -> newest) of transactions and manual entries
        combined_all = []
        for t in Transaction.objects.filter(account=account).order_by("date", "id"):
            combined_all.append(
                {
                    "kind": "transaction",
                    "obj": t,
                    "amount": t.amount,
                    "date": t.date,
                    "id": t.id,
                }
            )
        for m in ManualEntry.objects.filter(account=account).order_by("date", "id"):
            signed = m.amount if getattr(m, "is_income", False) else -abs(m.amount)
            combined_all.append(
                {
                    "kind": "manual",
                    "obj": m,
                    "amount": signed,
                    "date": m.date,
                    "id": getattr(m, "id", 0),
                }
            )

        # Ensure chronological order
        combined_all.sort(key=lambda x: (x["date"], x["id"]))

        # Find indices of transactions that have stored balances (anchors)
        anchors = [
            i
            for i, e in enumerate(combined_all)
            if e["kind"] == "transaction" and e["obj"].balance is not None
        ]

        transactions_to_update = []
        manual_entries_to_update = []

        if anchors:
            # Backfill before the first anchor
            first_idx = anchors[0]
            first_entry = combined_all[first_idx]
            first_entry["calc_balance"] = first_entry["obj"].balance
            # Work backwards
            for i in range(first_idx - 1, -1, -1):
                next_entry = combined_all[i + 1]
                cur = combined_all[i]
                prev_balance = (
                    next_entry.get("calc_balance", None) - next_entry["amount"]
                )
                cur["calc_balance"] = prev_balance
                if cur["kind"] == "transaction" and cur["obj"].balance is None:
                    cur["obj"].balance = prev_balance
                    transactions_to_update.append(cur["obj"])
                elif cur["kind"] == "manual" and cur["obj"].balance is None:
                    cur["obj"].balance = prev_balance
                    manual_entries_to_update.append(cur["obj"])

            # Fill between anchors and forward from last anchor
            for idx_idx, anchor_idx in enumerate(anchors):
                anchor_entry = combined_all[anchor_idx]
                anchor_entry["calc_balance"] = anchor_entry["obj"].balance
                saldo = anchor_entry["calc_balance"]
                end_idx = (
                    anchors[idx_idx + 1]
                    if idx_idx + 1 < len(anchors)
                    else len(combined_all)
                )
                for j in range(anchor_idx + 1, end_idx):
                    e = combined_all[j]
                    saldo += e["amount"]
                    e["calc_balance"] = saldo
                    if e["kind"] == "transaction" and e["obj"].balance is None:
                        e["obj"].balance = saldo
                        transactions_to_update.append(e["obj"])
                    elif e["kind"] == "manual" and e["obj"].balance is None:
                        e["obj"].balance = saldo
                        manual_entries_to_update.append(e["obj"])
        else:
            # No anchors: start from account starting balance and go forward
            saldo = account.starting_balance
            for e in combined_all:
                saldo += e["amount"]
                e["calc_balance"] = saldo
                if e["kind"] == "transaction" and e["obj"].balance is None:
                    e["obj"].balance = saldo
                    transactions_to_update.append(e["obj"])
                elif e["kind"] == "manual" and e["obj"].balance is None:
                    e["obj"].balance = saldo
                    manual_entries_to_update.append(e["obj"])

        # Persist any transaction and manual entry balance updates
        if transactions_to_update:
            Transaction.objects.bulk_update(transactions_to_update, ["balance"])
        if manual_entries_to_update:
            ManualEntry.objects.bulk_update(manual_entries_to_update, ["balance"])

        # Attach calculated balances to displayed objects for transactions and manual entries
        # (only for the selected account view)
        if account == selected_account:
            tx_map = {
                e["obj"].id: e for e in combined_all if e["kind"] == "transaction"
            }
            m_map = {e["obj"].id: e for e in combined_all if e["kind"] == "manual"}
            for t in transactions:
                if t.id in tx_map:
                    t.calculated_balance = tx_map[t.id].get("calc_balance")
                    if (
                        t.balance is None
                        and tx_map[t.id].get("calc_balance") is not None
                    ):
                        t.balance = tx_map[t.id].get("calc_balance")
            for m in manual:
                if m.id in m_map:
                    m.calculated_balance = m_map[m.id].get("calc_balance")

    # For display when no account is selected, use stored balance
    if not selected_account:
        for t in transactions:
            t.calculated_balance = t.balance if t.balance is not None else None
        for m in manual:
            m.calculated_balance = m.balance if m.balance is not None else None
    # --- End saldo calculation ---

    default_account, _ = Account.objects.get_or_create(name="Default")
    # Merge transactions and manual entries
    # After CSV reverse: lower ID = newer for transactions
    # For manual entries: higher ID = newer (sequential creation)
    # Put manual entries first (already sorted newest first), then transactions (already sorted newest first)
    combined = [{"kind": "manual", "obj": m} for m in manual] + [
        {"kind": "transaction", "obj": t} for t in transactions
    ]

    per_page = int(request.GET.get("per_page", "50"))
    paginator = Paginator(combined, per_page)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)
    income = (
        sum([t.amount for t in transactions if t.amount > 0])
        if transactions
        else Decimal("0")
    )
    expenses = (
        sum([t.amount for t in transactions if t.amount < 0])
        if transactions
        else Decimal("0")
    )
    manual_income = (
        sum([m.amount for m in manual if m.is_income]) if manual else Decimal("0")
    )
    manual_expenses = (
        sum([m.amount for m in manual if not m.is_income]) if manual else Decimal("0")
    )
    total_income = income + manual_income
    total_expenses = expenses + manual_expenses
    labels = Label.objects.all()
    label_sums = []
    for lbl in labels:
        s = sum([t.amount for t in transactions if t.label_id == lbl.id])
        s += sum([m.amount for m in manual if m.label_id == lbl.id])
        label_sums.append({"label": lbl.name, "sum": float(s)})
    groups = LabelGroup.objects.all()
    group_sums = []
    for group in groups:
        group_labels = group.label_set.all()
        group_label_sums = []
        for lbl in group_labels:
            s = sum([t.amount for t in transactions if t.label_id == lbl.id])
            s += sum([m.amount for m in manual if m.label_id == lbl.id])
            if s != 0:
                group_label_sums.append({"label": lbl.name, "sum": abs(float(s))})
        if group_label_sums:
            group_sums.append({"group": group.name, "sums": group_label_sums})
    month_totals = defaultdict(
        lambda: {"income": Decimal("0"), "expenses": Decimal("0")}
    )
    for t in transactions:
        key = f"{t.date.year}-{t.date.month:02d}"
        if t.amount is not None:
            if t.amount > 0:
                month_totals[key]["income"] += t.amount
            elif t.amount < 0:
                month_totals[key]["expenses"] += abs(t.amount)
    for m in manual:
        key = f"{m.date.year}-{m.date.month:02d}"
        if m.amount is not None:
            if getattr(m, "is_income", False):
                month_totals[key]["income"] += m.amount
            else:
                month_totals[key]["expenses"] += abs(m.amount)
    month_keys = sorted(month_totals.keys())
    monthly_labels = [
        datetime.strptime(k, "%Y-%m").strftime("%b %Y") for k in month_keys
    ]
    monthly_income = [float(month_totals[k]["income"]) for k in month_keys]
    monthly_expenses = [float(month_totals[k]["expenses"]) for k in month_keys]
    goals = SavingsGoal.objects.all()
    accounts_qs = Account.objects.all()
    account_info = []
    overall_balance = Decimal("0")
    for acc in accounts_qs:
        # Get the latest entry (transaction or manual) with a balance
        # After CSV reverse: lower transaction ID = newer transaction
        # For manual entries: higher ID = newer
        latest_transaction = (
            Transaction.objects.filter(account=acc)
            .exclude(balance__isnull=True)
            .order_by("id")
            .first()
        )
        latest_manual = (
            ManualEntry.objects.filter(account=acc)
            .exclude(balance__isnull=True)
            .order_by("-id")
            .first()
        )

        # Compare dates to find which is actually newer
        latest_balance = None
        if latest_transaction and latest_manual:
            # Both exist, compare by date and ID
            if (latest_manual.date, latest_manual.id) > (
                latest_transaction.date,
                latest_transaction.id,
            ):
                latest_balance = latest_manual.balance
            else:
                latest_balance = latest_transaction.balance
        elif latest_transaction:
            latest_balance = latest_transaction.balance
        elif latest_manual:
            latest_balance = latest_manual.balance

        if latest_balance is not None:
            bal = latest_balance
        else:
            # Fall back to calculating from starting balance
            acc_transactions = list(Transaction.objects.filter(account=acc))
            tx_sum = sum(t.amount for t in acc_transactions)
            # Get manual entries for this specific account
            acc_manual = ManualEntry.objects.filter(account=acc)
            manual_sum = sum(
                m.amount if m.is_income else -abs(m.amount) for m in acc_manual
            )
            bal = acc.starting_balance + tx_sum + manual_sum

        account_info.append(
            {
                "id": acc.id,
                "name": acc.name,
                "balance": float(bal),
                "is_main": acc.is_main,
            }
        )
        overall_balance += bal

    main_account = accounts_qs.filter(is_main=True).first()
    main_balance = None
    if main_account:
        ma = next((a for a in account_info if a["id"] == main_account.id), None)
        if ma:
            main_balance = ma["balance"]
    context = {
        "page_obj": page_obj,
        "income": float(total_income),
        "expenses": float(total_expenses),
        "label_sums": label_sums,
        "group_sums": group_sums,
        "goals": goals,
        "monthly_labels": monthly_labels,
        "monthly_income": monthly_income,
        "monthly_expenses": monthly_expenses,
        "accounts": account_info,
        "overall_balance": float(overall_balance),
        "main_balance": main_balance,
        "selected_account_id": selected_account_id,
        "per_page": per_page,
        "search_query": search_query,
    }
    return render(request, "tracker/dashboard.html", context)


def regenerate_labels(request):
    if request.method != "POST":
        return redirect("dashboard")
    with transaction.atomic():
        Transaction.objects.update(label=None)
    batch_size = int(request.POST.get("batch_size", "50") or 50)
    client_errors = 0
    labeled = 0
    skipped = 0
    batches_processed = 0
    while True:
        batch = list(
            Transaction.objects.filter(label__isnull=True).order_by("date", "id")[
                :batch_size
            ]
        )
        if not batch:
            break
        items = [(t.id, t.text, float(t.amount)) for t in batch]
        try:
            results = label_transactions(items)
            batches_processed += 1
        except Exception as e:
            client_errors += 1
            logging.exception(f"Batch {batches_processed + 1} labeling failed: {e}")
            continue
        with transaction.atomic():
            for tx_id, label_name, score in results:
                tx = next((t for t in batch if t.id == tx_id), None)
                if tx is None:
                    skipped += 1
                    continue
                if not label_name or label_name == "other":
                    lbl, _ = Label.objects.get_or_create(name="other")
                    tx.label = lbl
                    tx.save()
                    labeled += 1
                    continue
                lbl, _ = Label.objects.get_or_create(name=label_name)
                tx.label = lbl
                tx.save()
                labeled += 1
    remaining_unlabeled = Transaction.objects.filter(label__isnull=True).count()
    messages.success(
        request,
        f"Relabeled transactions: {labeled} labeled, {skipped} skipped, {client_errors} batch errors, {remaining_unlabeled} still unlabeled",
    )
    return redirect("dashboard")


def regenerate_descriptions(request):
    if request.method != "POST":
        return redirect("dashboard")
    with transaction.atomic():
        Transaction.objects.update(ai_description="")
    batch_size = int(request.POST.get("desc_batch_size", "50") or 50)
    client_errors = 0
    described = 0
    skipped = 0
    batches_processed = 0
    while True:
        batch = list(
            Transaction.objects.filter(ai_description="").order_by("date", "id")[
                :batch_size
            ]
        )
        if not batch:
            break
        items = [(t.id, t.text, float(t.amount)) for t in batch]
        try:
            results = generate_ai_descriptions(items)
            batches_processed += 1
        except Exception as e:
            client_errors += 1
            logging.exception(
                f"Batch {batches_processed + 1} description generation failed: {e}"
            )
            continue
        with transaction.atomic():
            for tx_id, description in results:
                tx = next((t for t in batch if t.id == tx_id), None)
                if tx is None:
                    skipped += 1
                    continue
                tx.ai_description = description
                tx.save()
                described += 1
    remaining_undescribed = Transaction.objects.filter(ai_description="").count()
    messages.success(
        request,
        f"Regenerated descriptions: {described} described, {skipped} skipped, {client_errors} batch errors, {remaining_undescribed} still undescribed",
    )
    return redirect("dashboard")
