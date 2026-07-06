"""
clipboard/urls.py
==================
URL patterns for the clipboard frontend (template views).

Registered at root in clipshare/urls.py
"""

from django.urls import path
from clipboard.views import (
    HubHomeView,
    ImageCompressorView,
    PdfConverterView,
    QrGeneratorView,
    HomeView,
    ResultView,
    ReceiveView,
    QRScanView,
    DownloadClipboardView,
    RegisterView,
    LoginView,
    LogoutView,
    DashboardView,
    DeveloperPageView,
    FeedbackPageView,
)

app_name = 'clipboard'

urlpatterns = [
    # Main Tool Hub Homepage
    path('', HubHomeView.as_view(), name='hub'),

    # Online Clipboard / File sharing
    path('clipboard/', HomeView.as_view(), name='home'),

    # ── Client-side Tools ────────────────────────────────────
    path('tools/image-compressor/', ImageCompressorView.as_view(), name='image_compressor'),
    path('tools/pdf-converter/', PdfConverterView.as_view(), name='pdf_converter'),
    path('tools/qr-generator/', QrGeneratorView.as_view(), name='qr_generator'),

    # Result page — shown after creating a clipboard
    path('result/<str:code>/', ResultView.as_view(), name='result'),

    # Receive page — enter code to retrieve
    path('receive/', ReceiveView.as_view(), name='receive'),

    # QR Scan / Share URL — /r/<code>/
    path('r/<str:code>/', QRScanView.as_view(), name='qr_scan'),

    # Download clipboard as TXT or JSON
    path('download/<str:code>/<str:fmt>/', DownloadClipboardView.as_view(), name='download'),

    # ── User Authentication ──────────────────────────────────
    path('register/', RegisterView.as_view(), name='register'),
    path('login/', LoginView.as_view(), name='login'),
    path('logout/', LogoutView.as_view(), name='logout'),
    path('dashboard/', DashboardView.as_view(), name='dashboard'),

    # ── Extra Pages ──────────────────────────────────────────
    path('developer/', DeveloperPageView.as_view(), name='developer'),
    path('feedback/', FeedbackPageView.as_view(), name='feedback'),
]
