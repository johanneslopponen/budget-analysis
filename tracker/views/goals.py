from django.shortcuts import redirect, render
from django.urls import reverse

from tracker.forms import SavingsGoalForm
from tracker.models import SavingsGoal


def add_goal(request):
    if request.method == "POST":
        form = SavingsGoalForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect(reverse("dashboard"))
    else:
        form = SavingsGoalForm()
    return render(request, "tracker/goal.html", {"form": form})


def edit_goal(request, pk):
    try:
        goal = SavingsGoal.objects.get(pk=pk)
    except SavingsGoal.DoesNotExist:
        return redirect(reverse("settings"))
    if request.method == "POST":
        form = SavingsGoalForm(request.POST, instance=goal)
        if form.is_valid():
            form.save()
            return redirect(reverse("settings"))
    else:
        form = SavingsGoalForm(instance=goal)
    return render(request, "tracker/edit_goal.html", {"form": form, "object": goal})


def delete_goal(request, pk):
    try:
        goal = SavingsGoal.objects.get(pk=pk)
    except SavingsGoal.DoesNotExist:
        return redirect(reverse("settings"))
    if request.method == "POST":
        goal.delete()
        return redirect(reverse("settings"))
    return render(request, "tracker/delete_goal.html", {"goal": goal})
