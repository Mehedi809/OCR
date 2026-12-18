from django.db import models
from django.db.models.functions import Lower


class Medicine(models.Model):
    """One row of the medicine database that scanned prescriptions are matched against."""

    brand = models.CharField(max_length=200, db_index=True)
    generic = models.CharField(max_length=200, blank=True, db_index=True)
    company = models.CharField(max_length=200, blank=True)
    strength = models.CharField(max_length=100, blank=True)
    form = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["brand", "company", "strength"]
        constraints = [
            models.UniqueConstraint(
                Lower("brand"), Lower("company"), Lower("strength"),
                name="uniq_medicine_brand_company_strength",
            )
        ]

    def __str__(self):
        return f"{self.brand} ({self.company})"


class ScanLog(models.Model):
    """Counts only. No image and no prescription text is ever stored."""

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    lines_read = models.PositiveIntegerField(default=0)
    matched = models.PositiveIntegerField(default=0)
    duration_ms = models.PositiveIntegerField(default=0)
