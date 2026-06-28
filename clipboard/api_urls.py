"""
clipboard/api_urls.py
======================
URL patterns for the clipboard REST API.

Registered under /api/ prefix in clipshare/urls.py
"""

from django.urls import path
from clipboard.api_views import ClipboardCreateView, ClipboardDetailView, FeedbackCreateView

app_name = 'clipboard_api'

urlpatterns = [
    # POST /api/clipboard/create/ — Create a new clipboard
    path('clipboard/create/', ClipboardCreateView.as_view(), name='create'),

    # GET/PATCH/DELETE /api/clipboard/<code>/ — Manage a clipboard
    path('clipboard/<str:code>/', ClipboardDetailView.as_view(), name='detail'),

    # POST /api/feedback/ — Submit feedback
    path('feedback/', FeedbackCreateView.as_view(), name='feedback'),
]
