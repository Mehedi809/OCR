from django.urls import include, path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter(trailing_slash=False)
router.register("admin/medicines", views.MedicineViewSet, basename="medicine")

urlpatterns = [
    path("health", views.HealthView.as_view()),
    path("scan", views.ScanView.as_view()),
    path("engines", views.EnginesView.as_view()),
    path("auth/login", views.LoginView.as_view()),
    path("auth/logout", views.LogoutView.as_view()),
    path("auth/me", views.MeView.as_view()),
    path("auth/change-password", views.ChangePasswordView.as_view()),
    path("admin/stats", views.StatsView.as_view()),
    path("", include(router.urls)),
]
