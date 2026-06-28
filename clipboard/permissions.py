"""
clipboard/permissions.py
=========================
Custom DRF permission classes for clipboard operations.

Classes:
  - IsOwnerOrReadOnly : Only the creator can modify/delete their clipboard.
"""

from rest_framework.permissions import BasePermission, SAFE_METHODS


class IsOwnerOrReadOnly(BasePermission):
    """
    Custom permission to only allow owners of a clipboard to edit/delete it.

    - Anonymous users: read-only (GET)
    - Authenticated users: full access to their own clipboards
    - Any user can read any clipboard (if they have the code)

    This permission works with the `user` field on the Clipboard model.
    For clipboards created anonymously (user=None), read is allowed but
    modification requires matching the IP address (or just allow for simplicity).
    """

    message = 'You do not have permission to modify this clipboard.'

    def has_permission(self, request, view):
        # All requests are allowed at the view level (checked at object level)
        return True

    def has_object_permission(self, request, view, obj):
        # Safe methods (GET, HEAD, OPTIONS) are always allowed
        if request.method in SAFE_METHODS:
            return True

        # If the clipboard was created by a logged-in user,
        # only that user can modify it
        if obj.user is not None:
            return request.user.is_authenticated and obj.user == request.user

        # Anonymous clipboards can be managed by anyone with the code
        # (The code itself serves as the "password" for deletion)
        return True
