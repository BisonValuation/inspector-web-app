from getpass import getpass

from django.contrib.auth import get_user_model
from django.contrib.auth.forms import SetPasswordForm
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction


class Command(BaseCommand):
    help = "Transfer the original app administrator and rotate its password."

    def handle(self, *args, **options):
        users = get_user_model().objects
        target = "colin@bisonvaluation.com"
        if users.filter(email__iexact=target).exists():
            raise CommandError(f"{target} already exists. No changes made.")
        try:
            admin = users.get(email__iexact="admin@email.com", is_active=True, is_superuser=True)
        except users.model.DoesNotExist:
            raise CommandError("Original active superuser account not found.") from None
        original = admin.email
        admin.email = target
        form = SetPasswordForm(admin, {
            "new_password1": getpass(f"New password for {target}: "),
            "new_password2": getpass("Confirm password: "),
        })
        if not form.is_valid():
            raise CommandError(form.errors.as_text())
        form.save(commit=False)
        with transaction.atomic():
            updated = users.filter(pk=admin.pk, email=original, is_active=True, is_superuser=True).update(
                email=target, password=admin.password,
            )
            if not updated:
                raise CommandError("Account changed. Transfer cancelled.")
        self.stdout.write(f"Admin login updated to {target}.")
