import os
from pathlib import Path

import bcrypt
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from api.models import AppUser


class Command(BaseCommand):
    help = "Apply the bundled idempotent Supabase PostgreSQL schema and migrations."

    def handle(self, *args, **options):
        if connection.vendor != "postgresql":
            raise CommandError("setup_database requires PostgreSQL. Set DATABASE_URL first.")
        database_dir = Path(__file__).resolve().parents[3] / "database"
        scripts = [
            "schema.sql",
            "migration_invoice_columns.sql",
            "migration_boolean_columns.sql",
            "migration_worker_link.sql",
            "migration_worker_ledger.sql",
            "migration_notifications_qr.sql",
        ]
        with connection.cursor() as cursor:
            for name in scripts:
                path = database_dir / name
                if not path.exists():
                    raise CommandError(f"Missing schema file: {path}")
                source = "\n".join(
                    line for line in path.read_text(encoding="utf-8").splitlines()
                    if not line.strip().startswith("--")
                )
                statements = [chunk.strip() for chunk in source.split(";") if chunk.strip()]
                for statement in statements:
                    cursor.execute(statement)
                self.stdout.write(self.style.SUCCESS(f"Applied {name}"))

        email = os.getenv("ADMIN_EMAIL")
        password = os.getenv("ADMIN_PASSWORD")
        if email and password and not AppUser.objects.filter(email=email).exists():
            encoded = bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=10)).decode()
            AppUser.objects.create(
                name=os.getenv("ADMIN_NAME", "Administrator"),
                email=email,
                password_hash=encoded,
                role="owner",
                is_approved=True,
                is_active=True,
            )
            self.stdout.write(self.style.SUCCESS("Created initial owner account."))
        self.stdout.write(self.style.SUCCESS("Supabase schema is ready."))
