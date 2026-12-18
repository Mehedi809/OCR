from django.core.management.base import BaseCommand

from medicines.models import Medicine
from medicines.sample_data import SAMPLE_MEDICINES


class Command(BaseCommand):
    help = "Insert the SAMPLE (unverified) demo medicines, only when the table is empty."

    def handle(self, *args, **options):
        if Medicine.objects.exists():
            self.stdout.write("Medicine table is not empty: no sample data added.")
            return
        Medicine.objects.bulk_create(
            [Medicine(brand=b, generic=g, company=c, strength=s, form=f) for b, g, c, s, f in SAMPLE_MEDICINES]
        )
        self.stdout.write(f"Added {len(SAMPLE_MEDICINES)} sample medicines.")
