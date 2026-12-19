import csv
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from django.conf import settings
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import filters, status, viewsets
from rest_framework.authtoken.models import Token
from rest_framework.decorators import action
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import AllowAny, IsAdminUser
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from . import importer, llm
from .matching import Catalog, match_lines
from .models import Medicine, ScanLog
from .ocr import ImageError, OCRUnavailable, open_image, read_lines
from .serializers import ChangePasswordSerializer, LoginSerializer, MedicineSerializer


class HealthView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []

    def get(self, request):
        return Response({"status": "ok"})


ENGINES = ("ocr", "llm", "both")


def _run_ocr(img, catalog) -> dict:
    started = time.monotonic()
    lines = read_lines(img)
    matches, unmatched = match_lines(lines, catalog, settings.MATCH_THRESHOLD)
    return {
        "engine": "ocr", "matches": matches, "unmatched": unmatched, "raw_lines": lines,
        "database_size": catalog.size, "duration_ms": round((time.monotonic() - started) * 1000),
    }


def _run_llm(img, catalog) -> dict:
    started = time.monotonic()
    items = llm.read_medicines(img)
    # The LLM only supplies names; company/generic come from our database, via the same matcher.
    queries = [f"{it['name']} {it['strength']}".strip() for it in items]
    matches, unmatched = match_lines(queries, catalog, settings.MATCH_THRESHOLD)
    shown = {q: it["line"] for q, it in zip(queries, items)}  # show the line as the AI read it
    for m in matches:
        m["line"] = shown.get(m["line"], m["line"])
    unmatched = [shown.get(q, q) for q in unmatched]
    return {
        "engine": "llm", "matches": matches, "unmatched": unmatched,
        "raw_lines": [it["line"] for it in items], "model": settings.LLM_MODEL,
        "database_size": catalog.size, "duration_ms": round((time.monotonic() - started) * 1000),
    }


def _failure(e: Exception) -> tuple[str, int]:
    """(message, HTTP status) for an engine error we expect; anything else is a real bug and is re-raised."""
    if isinstance(e, ImageError):
        return str(e), 400
    if isinstance(e, OCRUnavailable):
        return str(e), 503
    if isinstance(e, llm.LLMError):
        return str(e), e.status
    raise e


class EnginesView(APIView):
    """Tells the website which engines it may offer."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def get(self, request):
        return Response({"ocr": {"enabled": True}, "llm": llm.info()})


class ScanView(APIView):
    """Public: a customer uploads a prescription photo and gets the medicines found in it.

    Form field `engine`: "ocr" (default, Tesseract on the server), "llm" (a vision LLM reads it)
    or "both" (run both on the same photo and return the two results side by side).
    """

    permission_classes = [AllowAny]
    authentication_classes: list = []
    parser_classes = [MultiPartParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "scan"

    def post(self, request):
        upload = request.FILES.get("image")
        if upload is None:
            return Response({"detail": "Send the photo in a form field named 'image'."}, status=400)
        if upload.size > settings.MAX_UPLOAD_MB * 1024 * 1024:
            return Response({"detail": f"Image is larger than {settings.MAX_UPLOAD_MB} MB."}, status=413)
        engine = (request.data.get("engine") or "ocr").strip().lower()
        if engine not in ENGINES:
            return Response({"detail": "engine must be one of: ocr, llm, both."}, status=400)
        if engine != "ocr" and not llm.is_configured():
            return Response({"detail": "The AI engine is not set up on this server yet (LLM_API_KEY is missing)."}, status=503)
        started = time.monotonic()
        try:
            img = open_image(upload)
        except ImageError as e:
            return Response({"detail": str(e)}, status=400)
        catalog = Catalog.load()

        if engine == "both":
            # OCR is CPU work and the LLM is a network call: run them at the same time.
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = {"ocr": pool.submit(_run_ocr, img, catalog), "llm": pool.submit(_run_llm, img, catalog)}
            body: dict = {"engine": "both", "database_size": catalog.size}
            for name, fut in futures.items():
                try:
                    body[name] = fut.result()
                except Exception as e:  # one engine failing must not hide the other's result
                    detail, _ = _failure(e)
                    body[name] = {"engine": name, "error": detail}
            if "error" in body["ocr"] and "error" in body["llm"]:
                return Response({"detail": f"OCR: {body['ocr']['error']} · AI: {body['llm']['error']}"}, status=502)
            ok = [body[n] for n in ("ocr", "llm") if "error" not in body[n]]
            lines_read = sum(len(r["raw_lines"]) for r in ok)
            matched = max(len(r["matches"]) for r in ok)
        else:
            try:
                body = _run_llm(img, catalog) if engine == "llm" else _run_ocr(img, catalog)
            except (ImageError, OCRUnavailable, llm.LLMError) as e:
                detail, code = _failure(e)
                return Response({"detail": detail}, status=code)
            lines_read, matched = len(body["raw_lines"]), len(body["matches"])
        ms = round((time.monotonic() - started) * 1000)
        body["duration_ms"] = ms
        ScanLog.objects.create(lines_read=lines_read, matched=matched, duration_ms=ms)
        return Response(body)


class LoginView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):
        s = LoginSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        user = s.validated_data["user"]
        token, _ = Token.objects.get_or_create(user=user)
        return Response({"token": token.key, "username": user.username})


class LogoutView(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request):
        Token.objects.filter(user=request.user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        return Response({"username": request.user.username})


class ChangePasswordView(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request):
        s = ChangePasswordSerializer(data=request.data, context={"request": request})
        s.is_valid(raise_exception=True)
        request.user.set_password(s.validated_data["new_password"])
        request.user.save()
        Token.objects.filter(user=request.user).delete()
        token = Token.objects.create(user=request.user)
        return Response({"token": token.key})


class StatsView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        week_ago = timezone.now() - timedelta(days=7)
        return Response({
            "medicines": Medicine.objects.count(),
            "scans_total": ScanLog.objects.count(),
            "scans_7d": ScanLog.objects.filter(created_at__gte=week_ago).count(),
        })


class MedicineViewSet(viewsets.ModelViewSet):
    """Admin only: list/search/add/edit/delete medicines, import and export."""

    queryset = Medicine.objects.all()
    serializer_class = MedicineSerializer
    permission_classes = [IsAdminUser]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["brand", "generic", "company"]
    ordering_fields = ["brand", "generic", "company", "strength", "created_at"]

    @action(detail=False, methods=["post"], url_path="import", parser_classes=[MultiPartParser])
    def import_file(self, request):
        upload = request.FILES.get("file")
        if upload is None:
            return Response({"detail": "Choose a .csv or .xlsx file."}, status=400)
        if upload.size > settings.MAX_UPLOAD_MB * 1024 * 1024:
            return Response({"detail": f"File is larger than {settings.MAX_UPLOAD_MB} MB."}, status=413)
        try:
            rows = importer.read_rows(upload)
        except importer.ImportFileError as e:
            return Response({"detail": str(e)}, status=400)
        return Response(importer.import_rows(rows))

    @action(detail=False, methods=["get"], url_path="export")
    def export(self, request):
        resp = HttpResponse(content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = 'attachment; filename="medicines.csv"'
        resp.write("\ufeff")  # so Excel opens it as UTF-8
        w = csv.writer(resp)
        w.writerow(["brand", "generic", "company", "strength", "form"])
        for m in Medicine.objects.all().iterator():
            w.writerow([m.brand, m.generic, m.company, m.strength, m.form])
        return resp
