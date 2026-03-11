from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from .forms import (AccountForm, LabelForm, ManualEntryModelForm,
                    SavingsGoalForm, TransactionForm, UploadFileForm)
from .models import (Account, Label, LabelGroup, ManualEntry, SavingsGoal,
                     Transaction)


class ViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        # Create basic objects for use in tests
        cls.account = Account.objects.create(
            name="Test Account", starting_balance=1000, is_main=True
        )
        cls.label_group = LabelGroup.objects.create(name="Essentials")
        cls.label = Label.objects.create(name="Food")
        cls.label.groups.add(cls.label_group)
        cls.transaction = Transaction.objects.create(
            date="2023-01-01",
            text="Grocery",
            type="debit",
            amount=100,
            balance=900,
            label=cls.label,
            account=cls.account,
            imported=True,
            ai_description="Groceries",
        )
        cls.manual_entry = ManualEntry.objects.create(
            date="2023-01-02",
            text="Manual Income",
            amount=500,
            is_income=True,
            label=cls.label,
            account=cls.account,
        )
        cls.goal = SavingsGoal.objects.create(
            name="Vacation", target_amount=2000, current_amount=500
        )

    def test_accounts_list_view(self):
        url = reverse("accounts_list")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tracker/accounts.html")
        self.assertContains(response, self.account.name)

    def test_add_account_get(self):
        url = reverse("add_account")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tracker/add_account.html")
        self.assertIsInstance(response.context["form"], AccountForm)

    def test_add_account_post_valid(self):
        url = reverse("add_account")
        data = {"name": "New Account", "starting_balance": 500, "is_main": False}
        response = self.client.post(url, data)
        self.assertRedirects(response, reverse("accounts_list"))
        self.assertTrue(Account.objects.filter(name="New Account").exists())

    def test_add_account_post_invalid(self):
        url = reverse("add_account")
        data = {"name": "", "starting_balance": "", "is_main": False}
        response = self.client.post(url, data)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tracker/add_account.html")
        self.assertFormError(
            response.context["form"], "name", "This field is required."
        )

    def test_edit_account_get(self):
        url = reverse("edit_account", args=[self.account.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tracker/edit_account.html")
        self.assertIsInstance(response.context["form"], AccountForm)
        self.assertEqual(response.context["object"], self.account)

    def test_edit_account_post_valid(self):
        url = reverse("edit_account", args=[self.account.pk])
        data = {"name": "Updated Account", "starting_balance": 1500, "is_main": True}
        response = self.client.post(url, data)
        self.assertRedirects(response, reverse("accounts_list"))
        self.account.refresh_from_db()
        self.assertEqual(self.account.name, "Updated Account")
        self.assertEqual(self.account.starting_balance, 1500)

    def test_edit_account_post_invalid(self):
        url = reverse("edit_account", args=[self.account.pk])
        data = {"name": "", "starting_balance": "", "is_main": True}
        response = self.client.post(url, data)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tracker/edit_account.html")
        self.assertFormError(
            response.context["form"], "name", "This field is required."
        )

    def test_edit_account_not_found(self):
        url = reverse("edit_account", args=[9999])
        response = self.client.get(url)
        self.assertRedirects(response, reverse("accounts_list"))

    def test_delete_account_get(self):
        url = reverse("delete_account", args=[self.account.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tracker/delete_account.html")
        self.assertEqual(response.context["account"], self.account)

    def test_delete_account_post_main(self):
        url = reverse("delete_account", args=[self.account.pk])
        response = self.client.post(url)
        self.assertRedirects(response, reverse("accounts_list"))
        self.assertTrue(Account.objects.filter(pk=self.account.pk).exists())

    def test_delete_account_post_non_main(self):
        acc = Account.objects.create(
            name="Secondary", starting_balance=100, is_main=False
        )
        url = reverse("delete_account", args=[acc.pk])
        response = self.client.post(url)
        self.assertRedirects(response, reverse("accounts_list"))
        self.assertFalse(Account.objects.filter(pk=acc.pk).exists())

    def test_delete_account_not_found(self):
        url = reverse("delete_account", args=[9999])
        response = self.client.get(url)
        self.assertRedirects(response, reverse("accounts_list"))

    # clear.py
    def test_clear_data_get(self):
        url = reverse("clear_data")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tracker/clear.html")

    def test_clear_data_post(self):
        # Ensure objects exist before clearing
        self.assertTrue(Transaction.objects.exists())
        self.assertTrue(ManualEntry.objects.exists())
        self.assertTrue(Label.objects.exists())
        self.assertTrue(SavingsGoal.objects.exists())
        url = reverse("clear_data")
        response = self.client.post(url)
        self.assertRedirects(response, reverse("dashboard"))
        self.assertFalse(Transaction.objects.exists())
        self.assertFalse(ManualEntry.objects.exists())
        self.assertFalse(Label.objects.exists())
        self.assertFalse(SavingsGoal.objects.exists())

    # dashboard.py
    def test_dashboard_get(self):
        url = reverse("dashboard")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tracker/dashboard.html")
        self.assertContains(response, "Test Account")
        self.assertIn("page_obj", response.context)
        self.assertIn("income", response.context)
        self.assertIn("expenses", response.context)

    def test_dashboard_search(self):
        url = reverse("dashboard") + "?search=Grocery"
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Grocery")

    def test_dashboard_pagination(self):
        url = reverse("dashboard") + "?per_page=1"
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertIn("page_obj", response.context)
        self.assertEqual(response.context["per_page"], 1)

    def test_upload_csv_get(self):
        url = reverse("upload_csv")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tracker/upload.html")
        self.assertIsInstance(response.context["form"], UploadFileForm)

    def test_upload_csv_post_valid(self):
        url = reverse("upload_csv")
        csv_content = "Datum,Text,Typ,Belopp\n2023-01-03,Test,credit,200\n"
        file = SimpleUploadedFile(
            "test.csv", csv_content.encode("utf-8"), content_type="text/csv"
        )
        data = {"account": self.account.pk, "file": file}
        response = self.client.post(url, data)
        self.assertRedirects(response, reverse("dashboard"))
        self.assertTrue(Transaction.objects.filter(text="Test").exists())

    def test_upload_csv_post_invalid(self):
        url = reverse("upload_csv")
        file = SimpleUploadedFile("test.csv", b"", content_type="text/csv")
        data = {"account": self.account.pk, "file": file}
        response = self.client.post(url, data)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tracker/upload.html")
        self.assertIsInstance(response.context["form"], UploadFileForm)
        self.assertTrue(response.context["form"].errors)

    def test_regenerate_labels_post(self):
        url = reverse("regenerate_labels")
        response = self.client.post(url, {"batch_size": 1})
        self.assertRedirects(response, reverse("dashboard"))
        # Check success message in messages framework
        messages = list(response.wsgi_request._messages)
        self.assertTrue(any("Relabeled transactions" in str(m) for m in messages))

    def test_regenerate_labels_get(self):
        url = reverse("regenerate_labels")
        response = self.client.get(url)
        self.assertRedirects(response, reverse("dashboard"))

    def test_regenerate_descriptions_post(self):
        url = reverse("regenerate_descriptions")
        response = self.client.post(url, {"desc_batch_size": 1})
        self.assertRedirects(response, reverse("dashboard"))
        messages = list(response.wsgi_request._messages)
        self.assertTrue(any("Regenerated descriptions" in str(m) for m in messages))

    def test_regenerate_descriptions_get(self):
        url = reverse("regenerate_descriptions")
        response = self.client.get(url)
        self.assertRedirects(response, reverse("dashboard"))

    # goals.py
    def test_add_goal_get(self):
        url = reverse("add_goal")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tracker/goal.html")
        self.assertIsInstance(response.context["form"], SavingsGoalForm)

    def test_add_goal_post_valid(self):
        url = reverse("add_goal")
        data = {"name": "New Goal", "target_amount": 1000, "current_amount": 100}
        response = self.client.post(url, data)
        self.assertRedirects(response, reverse("dashboard"))
        self.assertTrue(SavingsGoal.objects.filter(name="New Goal").exists())

    def test_add_goal_post_invalid(self):
        url = reverse("add_goal")
        data = {"name": "", "target_amount": "", "current_amount": ""}
        response = self.client.post(url, data)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tracker/goal.html")
        self.assertFormError(
            response.context["form"], "name", "This field is required."
        )

    def test_edit_goal_get(self):
        url = reverse("edit_goal", args=[self.goal.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tracker/edit_goal.html")
        self.assertIsInstance(response.context["form"], SavingsGoalForm)
        self.assertEqual(response.context["object"], self.goal)

    def test_edit_goal_post_valid(self):
        url = reverse("edit_goal", args=[self.goal.pk])
        data = {"name": "Updated Goal", "target_amount": 3000, "current_amount": 500}
        response = self.client.post(url, data)
        self.assertRedirects(response, reverse("settings"))
        self.goal.refresh_from_db()
        self.assertEqual(self.goal.name, "Updated Goal")
        self.assertEqual(self.goal.target_amount, 3000)

    def test_edit_goal_post_invalid(self):
        url = reverse("edit_goal", args=[self.goal.pk])
        data = {"name": "", "target_amount": "", "current_amount": ""}
        response = self.client.post(url, data)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tracker/edit_goal.html")
        self.assertFormError(
            response.context["form"], "name", "This field is required."
        )

    def test_edit_goal_not_found(self):
        url = reverse("edit_goal", args=[9999])
        response = self.client.get(url)
        self.assertRedirects(response, reverse("settings"))

    def test_delete_goal_get(self):
        url = reverse("delete_goal", args=[self.goal.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tracker/delete_goal.html")
        self.assertEqual(response.context["goal"], self.goal)

    def test_delete_goal_post(self):
        url = reverse("delete_goal", args=[self.goal.pk])
        response = self.client.post(url)
        self.assertRedirects(response, reverse("settings"))
        self.assertFalse(SavingsGoal.objects.filter(pk=self.goal.pk).exists())

    def test_delete_goal_not_found(self):
        url = reverse("delete_goal", args=[9999])
        response = self.client.get(url)
        self.assertRedirects(response, reverse("settings"))

    # investments.py
    def test_investments_get(self):
        url = reverse("investments")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tracker/investments.html")
        self.assertIn("investments", response.context)
        self.assertIn("headers", response.context)
        self.assertIn("currency_totals", response.context)

    def test_investments_post_empty(self):
        url = reverse("investments")
        response = self.client.post(url, {})
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tracker/investments.html")
        self.assertIn("investments", response.context)

    # labels.py
    def test_add_label_get(self):
        url = reverse("add_label")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tracker/label.html")
        self.assertIsInstance(response.context["form"], LabelForm)

    def test_add_label_post_valid(self):
        url = reverse("add_label")
        data = {"name": "Transport", "groups": [self.label_group.pk]}
        response = self.client.post(url, data)
        self.assertRedirects(response, reverse("dashboard"))
        self.assertTrue(Label.objects.filter(name="Transport").exists())

    def test_add_label_post_invalid(self):
        url = reverse("add_label")
        data = {"name": "", "groups": []}
        response = self.client.post(url, data)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tracker/label.html")
        self.assertFormError(
            response.context["form"], "name", "This field is required."
        )

    def test_label_groups_get(self):
        url = reverse("label_groups")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tracker/label_groups.html")
        self.assertIn("groups", response.context)
        self.assertIn("labels", response.context)

    def test_label_groups_post_create_group(self):
        url = reverse("label_groups")
        data = {"create_group": "1", "group_name": "Leisure"}
        response = self.client.post(url, data)
        self.assertRedirects(response, url)
        self.assertTrue(LabelGroup.objects.filter(name="Leisure").exists())

    def test_label_groups_post_assign_labels(self):
        group = LabelGroup.objects.create(name="Bills")
        url = reverse("label_groups")
        data = {f"group_{group.id}": [self.label.pk]}
        response = self.client.post(url, data)
        self.assertRedirects(response, url)
        group.refresh_from_db()
        self.assertIn(self.label, group.label_set.all())

    # settings.py
    def test_settings_get(self):
        url = reverse("settings")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tracker/settings.html")
        self.assertIn("goals", response.context)

    def test_settings_post_regenerate_labels(self):
        url = reverse("settings")
        response = self.client.post(url, {"regenerate_labels": "1", "batch_size": 1})
        self.assertRedirects(response, url)
        messages = list(response.wsgi_request._messages)
        self.assertTrue(any("Relabeled transactions" in str(m) for m in messages))

    def test_settings_post_regenerate_descriptions(self):
        url = reverse("settings")
        response = self.client.post(
            url, {"regenerate_descriptions": "1", "desc_batch_size": 1}
        )
        self.assertRedirects(response, url)
        messages = list(response.wsgi_request._messages)
        self.assertTrue(any("Regenerated descriptions" in str(m) for m in messages))

    # transactions.py
    def test_add_manual_get(self):
        url = reverse("add_manual")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tracker/manual.html")
        self.assertIsInstance(response.context["form"], ManualEntryModelForm)

    def test_add_manual_post_valid(self):
        url = reverse("add_manual")
        data = {
            "date": "2023-01-10",
            "text": "Manual Expense",
            "amount": 50,
            "is_income": False,
            "label": self.label.pk,
            "account": self.account.pk,
        }
        response = self.client.post(url, data)
        self.assertRedirects(response, reverse("dashboard"))
        self.assertTrue(ManualEntry.objects.filter(text="Manual Expense").exists())

    def test_add_manual_post_invalid(self):
        url = reverse("add_manual")
        data = {"date": "", "text": "", "amount": "", "is_income": False}
        response = self.client.post(url, data)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tracker/manual.html")
        self.assertFormError(
            response.context["form"], "date", "This field is required."
        )
        self.assertFormError(
            response.context["form"], "text", "This field is required."
        )
        self.assertFormError(
            response.context["form"], "amount", "This field is required."
        )

    def test_edit_transaction_get(self):
        url = reverse("edit_transaction", args=[self.transaction.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tracker/edit_transaction.html")
        self.assertIsInstance(response.context["form"], TransactionForm)
        self.assertEqual(response.context["object"], self.transaction)

    def test_edit_transaction_post_valid(self):
        url = reverse("edit_transaction", args=[self.transaction.pk])
        data = {
            "date": "2023-01-01",
            "text": "Updated Grocery",
            "type": "debit",
            "amount": 120,
            "balance": 880,
            "label": self.label.pk,
            "account": self.account.pk,
            "imported": True,
            "ai_description": "Updated groceries",
        }
        response = self.client.post(url, data)
        self.assertRedirects(response, reverse("dashboard"))
        self.transaction.refresh_from_db()
        self.assertEqual(self.transaction.text, "Updated Grocery")
        self.assertEqual(self.transaction.amount, 120)

    def test_edit_transaction_post_invalid(self):
        url = reverse("edit_transaction", args=[self.transaction.pk])
        data = {
            "date": "",
            "text": "",
            "type": "",
            "amount": "",
            "balance": "",
            "label": "",
            "account": "",
            "imported": True,
            "ai_description": "",
        }
        response = self.client.post(url, data)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tracker/edit_transaction.html")
        self.assertFormError(
            response.context["form"], "date", "This field is required."
        )
        self.assertFormError(
            response.context["form"], "text", "This field is required."
        )
        self.assertFormError(
            response.context["form"], "amount", "This field is required."
        )

    def test_edit_transaction_not_found(self):
        url = reverse("edit_transaction", args=[9999])
        response = self.client.get(url)
        self.assertRedirects(response, reverse("dashboard"))

    def test_edit_manual_get(self):
        url = reverse("edit_manual", args=[self.manual_entry.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tracker/edit_manual.html")
        self.assertIsInstance(response.context["form"], ManualEntryModelForm)
        self.assertEqual(response.context["object"], self.manual_entry)

    def test_edit_manual_post_valid(self):
        url = reverse("edit_manual", args=[self.manual_entry.pk])
        data = {
            "date": "2023-01-02",
            "text": "Updated Manual Income",
            "amount": 600,
            "is_income": True,
            "label": self.label.pk,
            "account": self.account.pk,
        }
        response = self.client.post(url, data)
        self.assertRedirects(response, reverse("dashboard"))
        self.manual_entry.refresh_from_db()
        self.assertEqual(self.manual_entry.text, "Updated Manual Income")
        self.assertEqual(self.manual_entry.amount, 600)

    def test_edit_manual_post_invalid(self):
        url = reverse("edit_manual", args=[self.manual_entry.pk])
        data = {
            "date": "",
            "text": "",
            "amount": "",
            "is_income": True,
            "label": "",
            "account": "",
        }
        response = self.client.post(url, data)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tracker/edit_manual.html")
        self.assertFormError(
            response.context["form"], "date", "This field is required."
        )
        self.assertFormError(
            response.context["form"], "text", "This field is required."
        )
        self.assertFormError(
            response.context["form"], "amount", "This field is required."
        )

    def test_edit_manual_not_found(self):
        url = reverse("edit_manual", args=[9999])
        response = self.client.get(url)
        self.assertRedirects(response, reverse("dashboard"))
