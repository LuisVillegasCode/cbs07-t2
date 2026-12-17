from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from tickets.views import perfil

from .health import salud
from .reportes import csp_report

urlpatterns = [
    path("admin/", admin.site.urls),
    path("salud/", salud, name="salud"),
    path("csp-report/", csp_report, name="csp_report"),
    path(
        "login/",
        auth_views.LoginView.as_view(
            template_name="registration/login.html",
        ),
        name="login",
    ),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("perfil/", perfil, name="perfil"),
    path("tickets/", include("tickets.urls")),
]
