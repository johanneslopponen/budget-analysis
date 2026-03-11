from django.shortcuts import redirect, render
from django.urls import reverse

from tracker.forms import LabelForm
from tracker.models import Label, LabelGroup


def add_label(request):
    if request.method == "POST":
        form = LabelForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect(reverse("dashboard"))
    else:
        form = LabelForm()
    return render(request, "tracker/label.html", {"form": form})


def label_groups(request):
    groups = LabelGroup.objects.prefetch_related("label_set").all()
    labels = Label.objects.all()
    if request.method == "POST":
        if "create_group" in request.POST:
            name = request.POST.get("group_name")
            if name:
                LabelGroup.objects.create(name=name)
                return redirect("label_groups")
        else:
            for group in groups:
                group_key = f"group_{group.id}"
                if group_key in request.POST:
                    selected_labels = request.POST.getlist(group_key)
                    group.label_set.set(selected_labels)
            return redirect("label_groups")
    return render(
        request, "tracker/label_groups.html", {"groups": groups, "labels": labels}
    )
