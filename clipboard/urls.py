"""
clipboard/urls.py
==================
URL patterns for the clipboard frontend (template views).

Registered at root in clipshare/urls.py
"""

from django.urls import path
from clipboard.views import (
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
    # Homepage — paste/upload and send
    path('', HomeView.as_view(), name='home'),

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
