from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse

from tracker.models import Label, ManualEntry, SavingsGoal, Transaction


def clear_data(request):
    if request.method == "POST":
        with transaction.atomic():
            Transaction.objects.all().delete()
            ManualEntry.objects.all().delete()
            Label.objects.all().delete()
            SavingsGoal.objects.all().delete()
        return redirect(reverse("dashboard"))
    return render(request, "tracker/clear.html")
