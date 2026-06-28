"""
ClipShare ASGI entry point (for async support / Channels in future).
"""

import os
from django.core.asgi import get_asgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'clipshare.settings')
application = get_asgi_application()
