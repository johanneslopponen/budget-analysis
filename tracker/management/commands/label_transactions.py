from typing import List, Tuple

from django.core.management.base import BaseCommand
from django.db import transaction

from tracker.gemini_labeler import label_transactions
from tracker.models import Label, Transaction


class Command(BaseCommand):
    help = "Label unlabeled transactions using Gemini LLM"

    def add_arguments(self, parser):
        parser.add_argument(
            "--batch-size",
            type=int,
            default=100,
            help="Number of transactions per Gemini call (default 100)",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Don't save changes, just print what would be done",
        )

    def handle(self, *args, **options):
        batch_size = options["batch_size"]
        dry_run = options["dry_run"]

        qs = Transaction.objects.filter(label__isnull=True).order_by("date", "id")
        total = qs.count()
        self.stdout.write(f"Found {total} unlabeled transactions")

        idx = 0
        while True:
            batch = list(qs[idx : idx + batch_size])
            if not batch:
                break
            items = [(t.id, t.text, float(t.amount)) for t in batch]
            self.stdout.write(
                f"Processing batch {idx // batch_size + 1} with {len(items)} items"
            )
            results = label_transactions(items)

            # Persist labels
            with transaction.atomic():
                for tx_id, label_name, score in results:
                    tx = next((t for t in batch if t.id == tx_id), None)
                    if tx is None:
                        continue
                    if not label_name:
                        continue
                    label_obj, _ = Label.objects.get_or_create(name=label_name)
                    self.stdout.write(
                        f'TX {tx.id}: "{tx.text}" -> {label_obj.name} (score={score})'
                    )
                    if not dry_run:
                        tx.label = label_obj
                        tx.save()

            idx += batch_size

        self.stdout.write("Done")
