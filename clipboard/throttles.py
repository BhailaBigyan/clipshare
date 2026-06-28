"""
clipboard/throttles.py
=======================
Custom DRF throttle classes for the clipboard API.

Throttle classes:
  - ClipboardCreateThrottle  : Rate-limits clipboard creation (30/hour per IP)
  - ClipboardRetrieveThrottle: Rate-limits clipboard retrieval (120/hour per IP)

These prevent abuse and guessing attacks on the 6-character code space.
"""

from rest_framework.throttling import AnonRateThrottle, UserRateThrottle


class ClipboardCreateThrottle(AnonRateThrottle):
    """
    Limits clipboard creation to prevent spam and abuse.
    Rate: 30 requests per hour for anonymous users.
    Configurable via REST_FRAMEWORK['DEFAULT_THROTTLE_RATES']['clipboard_create'].
    """
    scope = 'clipboard_create'


class ClipboardRetrieveThrottle(AnonRateThrottle):
    """
    Limits clipboard retrieval to prevent brute-force guessing of codes.
    Rate: 120 requests per hour for anonymous users.
    Configurable via REST_FRAMEWORK['DEFAULT_THROTTLE_RATES']['clipboard_retrieve'].
    """
    scope = 'clipboard_retrieve'


class ClipboardUserCreateThrottle(UserRateThrottle):
    """
    Higher limit for authenticated users creating clipboards.
    Rate: 200 requests per hour.
    """
    scope = 'clipboard_create'
    rate = '200/hour'
