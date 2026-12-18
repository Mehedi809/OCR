import io
import shutil
import unittest

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from openpyxl import Workbook
from PIL import Image, ImageDraw, ImageFont
from rest_framework.test import APIClient, APITestCase

from .matching import Catalog, match_lines, tokens_of
from .models import Medicine

ROWS = [
    dict(id=1, brand="Napa", generic="Paracetamol", company="Beximco", strength="500 mg", form="Tablet"),
    dict(id=2, brand="Napa", generic="Paracetamol", company="Beximco", strength="120 mg/5 ml", form="Syrup"),
    dict(id=3, brand="Seclo", generic="Omeprazole", company="Square", strength="20 mg", form="Capsule"),
    dict(id=4, brand="Zimax", generic="Azithromycin", company="Square", strength="500 mg", form="Tablet"),
]


def prescription_png(lines: list[str]) -> io.BytesIO:
    img = Image.new("RGB", (1000, 120 + 60 * len(lines)), "white")
    d = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=32)
    for i, ln in enumerate(lines):
        d.text((40, 40 + 60 * i), ln, fill="black", font=font)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    buf.seek(0)
    buf.name = "rx.png"
    return buf


def table_prescription_png(names: list[str]) -> io.BytesIO:
    """A prescription with the medicines in a ruled table, like many printed ones."""
    row_h, top = 70, 60
    img = Image.new("RGB", (1000, top + row_h * (len(names) + 1) + 40), "white")
    d = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=30)
    cols = [30, 130, 560, 760, 970]
    rows = [("SL", "Medicine", "Strength", "Instruction")] + [
        (f"{i + 1:02d}", n, "500 mg", "1-0-1") for i, n in enumerate(names)
    ]
    for r, cells in enumerate(rows):
        y = top + r * row_h
        for c, text in enumerate(cells):
            d.text((cols[c] + 12, y + 18), text, fill="black", font=font)
    for r in range(len(rows) + 1):  # horizontal rules
        y = top + r * row_h
        d.line([(cols[0], y), (cols[-1], y)], fill="black", width=3)
    for x in cols:  # vertical rules
        d.line([(x, top), (x, top + row_h * len(rows))], fill="black", width=3)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    buf.seek(0)
    buf.name = "table.png"
    return buf


class MatchingTests(unittest.TestCase):
    def setUp(self):
        self.cat = Catalog(ROWS)

    def test_tokens_strip_noise(self):
        self.assertEqual(tokens_of("1) Tab. Napa 500 mg 1+1+1 5 days"), ["napa"])
        self.assertEqual(tokens_of("2) Cap. Seclo20 mg 1+0+1"), ["seclo"])
        self.assertEqual(tokens_of("4) Tab: 2imax S00 mg"), ["zimax"])

    def test_exact_and_misread_names_match(self):
        m, _ = match_lines(["Tab. Napa 500 mg", "Cap. Secto 20mg", "Tab. 2imax 500"], self.cat, 75)
        self.assertEqual({x["medicine"]["brand"] for x in m}, {"Napa", "Seclo", "Zimax"})

    def test_strength_picks_the_right_variant(self):
        m, _ = match_lines(["Syp. Napa 120 mg/5 ml"], self.cat, 75)
        self.assertEqual(m[0]["medicine"]["form"], "Syrup")
        self.assertEqual(len(m[0]["variants"]), 1)

    def test_generic_name_matches_and_lists_brands(self):
        m, _ = match_lines(["Tab. Omeprazole 20 mg"], self.cat, 75)
        self.assertEqual(m[0]["kind"], "generic")
        self.assertEqual(m[0]["brands"][0]["brand"], "Seclo")

    def test_noise_lines_do_not_match(self):
        m, un = match_lines(["Dr. Sample Name, MBBS", "Date: 18/12/2026", "Follow up after 7 days"], self.cat, 75)
        self.assertEqual(m, [])

    def test_empty_catalog(self):
        m, _ = match_lines(["Tab. Napa 500 mg"], Catalog([]), 75)
        self.assertEqual(m, [])


class ApiTests(APITestCase):
    def setUp(self):
        U = get_user_model()
        U.objects.create_superuser("boss", password="correct-horse-9")
        U.objects.create_user("customer", password="whatever-pass-1")
        self.anon = APIClient()

    def admin(self):
        r = self.anon.post("/api/auth/login", {"username": "boss", "password": "correct-horse-9"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION="Token " + r.data["token"])
        return c

    def test_health_is_public(self):
        self.assertEqual(self.anon.get("/api/health").status_code, 200)

    def test_admin_endpoints_need_admin(self):
        self.assertEqual(self.anon.get("/api/admin/medicines").status_code, 401)
        bad = self.anon.post("/api/auth/login", {"username": "customer", "password": "whatever-pass-1"}, format="json")
        self.assertEqual(bad.status_code, 400)  # normal users cannot get an admin token
        bad2 = self.anon.post("/api/auth/login", {"username": "boss", "password": "nope"}, format="json")
        self.assertEqual(bad2.status_code, 400)

    def test_crud_and_duplicates(self):
        c = self.admin()
        body = dict(brand="Napa", generic="Paracetamol", company="Beximco", strength="500 mg", form="Tablet")
        r = c.post("/api/admin/medicines", body, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        dup = c.post("/api/admin/medicines", {**body, "brand": "NAPA"}, format="json")
        self.assertEqual(dup.status_code, 400)
        pk = r.data["id"]
        self.assertEqual(c.patch(f"/api/admin/medicines/{pk}", {"strength": "650 mg"}, format="json").status_code, 200)
        found = c.get("/api/admin/medicines", {"search": "parace"})
        self.assertEqual(found.data["count"], 1)
        self.assertEqual(c.delete(f"/api/admin/medicines/{pk}").status_code, 204)
        self.assertEqual(Medicine.objects.count(), 0)

    def test_csv_import_creates_updates_and_reports(self):
        c = self.admin()
        csv1 = "Brand Name,Generic,Company,Strength,Form\nNapa,Paracetamol,Beximco,500 mg,Tablet\n,Nothing,X,1,Y\nSeclo,Omeprazole,Square,20 mg,Capsule\n"
        up = SimpleUploadedFile("m.csv", csv1.encode(), content_type="text/csv")
        r = c.post("/api/admin/medicines/import", {"file": up}, format="multipart")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual((r.data["created"], r.data["skipped"]), (2, 1))
        csv2 = "brand,generic,company,strength,form\nnapa,Paracetamol (updated),beximco,500 mg,Tablet\nZimax,Azithromycin,Square,500 mg,Tablet\n"
        r = c.post("/api/admin/medicines/import",
                   {"file": SimpleUploadedFile("m.csv", csv2.encode())}, format="multipart")
        self.assertEqual((r.data["created"], r.data["updated"]), (1, 1))
        self.assertEqual(Medicine.objects.count(), 3)

    def test_xlsx_import_and_export(self):
        c = self.admin()
        wb = Workbook()
        ws = wb.active
        ws.append(["brand", "generic", "company", "strength", "form"])
        ws.append(["Maxpro", "Esomeprazole", "Renata", "20 mg", "Tablet"])
        buf = io.BytesIO()
        wb.save(buf)
        r = c.post("/api/admin/medicines/import", {"file": SimpleUploadedFile("m.xlsx", buf.getvalue())}, format="multipart")
        self.assertEqual(r.data["created"], 1, r.content)
        out = c.get("/api/admin/medicines/export")
        self.assertIn("Maxpro", out.content.decode("utf-8-sig"))

    def test_bad_import_file(self):
        c = self.admin()
        r = c.post("/api/admin/medicines/import", {"file": SimpleUploadedFile("m.pdf", b"x")}, format="multipart")
        self.assertEqual(r.status_code, 400)
        r = c.post("/api/admin/medicines/import", {"file": SimpleUploadedFile("m.csv", b"foo,bar\n1,2\n")}, format="multipart")
        self.assertEqual(r.status_code, 400)

    def test_scan_rejects_non_images(self):
        r = self.anon.post("/api/scan", {"image": SimpleUploadedFile("x.png", b"not an image")}, format="multipart")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.anon.post("/api/scan", {}, format="multipart").status_code, 400)

    @unittest.skipUnless(shutil.which("tesseract"), "tesseract not installed")
    def test_new_medicine_is_detected_after_admin_adds_it(self):
        """The main requirement: a medicine added in the admin side is detected by later scans."""
        photo = ["Dr. Sample, MBBS", "1) Tab. Napa 500 mg   1+1+1", "2) Tab. Rabeloc 20 mg   1+0+0"]
        Medicine.objects.create(brand="Napa", generic="Paracetamol", company="Beximco", strength="500 mg")

        first = self.anon.post("/api/scan", {"image": prescription_png(photo)}, format="multipart")
        self.assertEqual(first.status_code, 200, first.content)
        self.assertEqual([m["medicine"]["brand"] for m in first.data["matches"]], ["Napa"])

        r = self.admin().post("/api/admin/medicines",
                              dict(brand="Rabeloc", generic="Rabeprazole", company="Example Pharma",
                                   strength="20 mg", form="Tablet"), format="json")
        self.assertEqual(r.status_code, 201)

        second = self.anon.post("/api/scan", {"image": prescription_png(photo)}, format="multipart")
        brands = sorted(m["medicine"]["brand"] for m in second.data["matches"])
        self.assertEqual(brands, ["Napa", "Rabeloc"])
        stats = self.admin().get("/api/admin/stats")
        self.assertEqual(stats.data["scans_total"], 2)

    @unittest.skipUnless(shutil.which("tesseract"), "tesseract not installed")
    def test_medicines_in_a_ruled_table_are_all_read(self):
        """Regression: table borders used to make Tesseract skip whole rows."""
        names = ["Napa", "Amodis", "Ciprocin", "Fexo", "Losectil", "Maxpro", "Monas"]
        for n in names:
            Medicine.objects.create(brand=n, generic=n + "x", company="Example", strength="500 mg")
        r = self.anon.post("/api/scan", {"image": table_prescription_png(names)}, format="multipart")
        self.assertEqual(r.status_code, 200, r.content)
        found = sorted(m["medicine"]["brand"] for m in r.data["matches"])
        self.assertEqual(found, sorted(names))
