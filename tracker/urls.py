from django.urls import path

from tracker.views.accounts import (accounts_list, add_account, delete_account,
                                    edit_account)
from tracker.views.clear import clear_data
from tracker.views.dashboard import (dashboard, regenerate_descriptions,
                                     regenerate_labels, upload_csv)
from tracker.views.goals import add_goal, delete_goal, edit_goal
from tracker.views.investments import investments
from tracker.views.labels import add_label, label_groups
from tracker.views.settings import settings
from tracker.views.transactions import (add_manual, edit_manual,
                                        edit_transaction)

urlpatterns = [
    path("", dashboard, name="dashboard"),
    path("upload/", upload_csv, name="upload_csv"),
    path("add/manual/", add_manual, name="add_manual"),
    path("label/add/", add_label, name="add_label"),
    path("goal/add/", add_goal, name="add_goal"),
    path("goal/edit/<int:pk>/", edit_goal, name="edit_goal"),
    path("goal/delete/<int:pk>/", delete_goal, name="delete_goal"),
    path("clear/", clear_data, name="clear_data"),
    path("investments/", investments, name="investments"),
    path("labels/regenerate/", regenerate_labels, name="regenerate_labels"),
    path(
        "descriptions/regenerate/",
        regenerate_descriptions,
        name="regenerate_descriptions",
    ),
    path("label-groups/", label_groups, name="label_groups"),
    path("settings/", settings, name="settings"),
    path("edit/transaction/<int:pk>/", edit_transaction, name="edit_transaction"),
    path("edit/manual/<int:pk>/", edit_manual, name="edit_manual"),
    path("accounts/", accounts_list, name="accounts_list"),
    path("accounts/add/", add_account, name="add_account"),
    path("accounts/edit/<int:pk>/", edit_account, name="edit_account"),
    path("accounts/delete/<int:pk>/", delete_account, name="delete_account"),
]
