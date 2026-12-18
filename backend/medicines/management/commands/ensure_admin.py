import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Create the admin account from ADMIN_USERNAME / ADMIN_PASSWORD if it does not exist yet."

    def handle(self, *args, **options):
        username = os.environ.get("ADMIN_USERNAME", "admin")
        password = os.environ.get("ADMIN_PASSWORD", "")
        if not password:
            self.stdout.write("ADMIN_PASSWORD not set: skipping admin creation.")
            return
        User = get_user_model()
        user = User.objects.filter(username=username).first()
        if user is None:
            User.objects.create_superuser(username=username, password=password)
            self.stdout.write(f"Created admin user '{username}'.")
        elif os.environ.get("ADMIN_RESET_PASSWORD") == "1":
            user.set_password(password)
            user.is_staff = user.is_superuser = True
            user.save()
            self.stdout.write(f"Reset password for '{username}'.")
        else:
            self.stdout.write(f"Admin '{username}' already exists (password unchanged).")
