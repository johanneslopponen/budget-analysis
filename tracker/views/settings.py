from django.contrib import messages
from django.db import transaction
from django.shortcuts import redirect, render

from tracker.gemini_labeler import generate_ai_descriptions, label_transactions
from tracker.models import SavingsGoal, Transaction


def settings(request):
    if request.method == "POST":
        if "regenerate_labels" in request.POST:
            with transaction.atomic():
                Transaction.objects.update(label=None)
            batch_size = int(request.POST.get("batch_size", "50") or 50)
            client_errors = 0
            labeled = 0
            skipped = 0
            batches_processed = 0
            while True:
                batch = list(
                    Transaction.objects.filter(label__isnull=True).order_by(
                        "date", "id"
                    )[:batch_size]
                )
                if not batch:
                    break
                items = [(t.id, t.text, float(t.amount)) for t in batch]
                try:
                    results = label_transactions(items)
                    batches_processed += 1
                except Exception as e:
                    client_errors += 1
                    continue
                with transaction.atomic():
                    for tx_id, label_name, score in results:
                        tx = next((t for t in batch if t.id == tx_id), None)
                        if tx is None:
                            skipped += 1
                            continue
                        if not label_name or label_name == "other":
                            from tracker.models import Label

                            lbl, _ = Label.objects.get_or_create(name="other")
                            tx.label = lbl
                            tx.save()
                            labeled += 1
                            continue
                        from tracker.models import Label

                        lbl, _ = Label.objects.get_or_create(name=label_name)
                        tx.label = lbl
                        tx.save()
                        labeled += 1
            remaining_unlabeled = Transaction.objects.filter(label__isnull=True).count()
            messages.success(
                request,
                f"Relabeled transactions: {labeled} labeled, {skipped} skipped, {client_errors} batch errors, {remaining_unlabeled} still unlabeled",
            )
            return redirect("settings")
        elif "regenerate_descriptions" in request.POST:
            with transaction.atomic():
                Transaction.objects.update(ai_description="")
            batch_size = int(request.POST.get("desc_batch_size", "50") or 50)
            client_errors = 0
            described = 0
            skipped = 0
            batches_processed = 0
            while True:
                batch = list(
                    Transaction.objects.filter(ai_description="").order_by(
                        "date", "id"
                    )[:batch_size]
                )
                if not batch:
                    break
                items = [(t.id, t.text, float(t.amount)) for t in batch]
                try:
                    results = generate_ai_descriptions(items)
                    batches_processed += 1
                except Exception as e:
                    client_errors += 1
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
            remaining_undescribed = Transaction.objects.filter(
                ai_description=""
            ).count()
            messages.success(
                request,
                f"Regenerated descriptions: {described} described, {skipped} skipped, {client_errors} batch errors, {remaining_undescribed} still undescribed",
            )
            return redirect("settings")
    goals = SavingsGoal.objects.all()
    return render(request, "tracker/settings.html", {"goals": goals})
