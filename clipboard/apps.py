"""
clipboard/apps.py
==================
AppConfig for the clipboard application.
"""

from django.apps import AppConfig


class ClipboardConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'clipboard'
    verbose_name = 'ClipShare Clipboard'
