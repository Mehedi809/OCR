import csv
import time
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

from . import importer
from .matching import Catalog, match_lines
from .models import Medicine, ScanLog
from .ocr import ImageError, OCRUnavailable, open_image, read_lines
from .serializers import ChangePasswordSerializer, LoginSerializer, MedicineSerializer


class HealthView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []

    def get(self, request):
        return Response({"status": "ok"})


class ScanView(APIView):
    """Public: a customer uploads a prescription photo and gets the medicines found in it."""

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
        started = time.monotonic()
        try:
            img = open_image(upload)
            lines = read_lines(img)
        except ImageError as e:
            return Response({"detail": str(e)}, status=400)
        except OCRUnavailable as e:
            return Response({"detail": str(e)}, status=503)
        catalog = Catalog.load()
        matches, unmatched = match_lines(lines, catalog, settings.MATCH_THRESHOLD)
        ms = round((time.monotonic() - started) * 1000)
        ScanLog.objects.create(lines_read=len(lines), matched=len(matches), duration_ms=ms)
        return Response({
            "matches": matches,
            "unmatched": unmatched,
            "raw_lines": lines,
            "database_size": catalog.size,
            "duration_ms": ms,
        })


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
