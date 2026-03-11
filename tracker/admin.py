from django.contrib import admin

from .models import Label, ManualEntry, SavingsGoal, Transaction

admin.site.register(Transaction)
admin.site.register(Label)
admin.site.register(ManualEntry)
admin.site.register(SavingsGoal)
