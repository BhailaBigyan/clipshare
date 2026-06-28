"""
ClipShare — Root URL Configuration
====================================
Wires together:
  - Admin panel
  - API endpoints (DRF)
  - API documentation (Swagger / ReDoc)
  - Template-based frontend views
"""

from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularSwaggerView,
    SpectacularRedocView,
)

urlpatterns = [
    # ── Django Admin ──────────────────────────────────────────
    path('admin/', admin.site.urls),

    # ── API Endpoints ─────────────────────────────────────────
    # All clipboard REST API routes are handled by the clipboard app
    path('api/', include('clipboard.api_urls')),

    # ── OpenAPI Schema & Docs ──────────────────────────────────
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
    path('api/redoc/', SpectacularRedocView.as_view(url_name='schema'), name='redoc'),

    # ── Template-based Frontend ───────────────────────────────
    path('', include('clipboard.urls')),
]

# ── Serve media files during development ──────────────────────
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
