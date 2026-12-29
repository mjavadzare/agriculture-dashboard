from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.utils.translation import gettext_lazy as _

from agent.api import agent_router
from iot.api import iot_router
from website.api import api as orchard_api

orchard_api.add_router("/v1/iot", iot_router)
orchard_api.add_router("/v1/agent", agent_router)

urlpatterns = [
    path("i18n/", include("django.conf.urls.i18n")),
    path("admin/", admin.site.urls),
    path("api/", orchard_api.urls),
    path("account/", include("account.urls")),
    path("iot/", include("iot.urls")),
    path("copilot/", include("agent.urls")),
    path("", include("website.urls")),
]

admin.site.site_header = _("Classic Orchard Administration")
admin.site.index_title = _("Orchard Platform Admin Panel")

# Only serve static/media through Django in local DEBUG mode (WhiteNoise/Nginx handles prod)
if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
