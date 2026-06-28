"""
clipboard/api_views.py
=======================
DRF class-based API views for clipboard operations.

Endpoints:
  POST   /api/clipboard/create/     → ClipboardCreateView
  GET    /api/clipboard/<code>/     → ClipboardDetailView
  DELETE /api/clipboard/<code>/     → ClipboardDetailView
  PATCH  /api/clipboard/<code>/     → ClipboardDetailView
"""

import logging
from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema, OpenApiParameter

from clipboard.serializers import (
    ClipboardCreateSerializer,
    ClipboardRetrieveSerializer,
    ClipboardUpdateSerializer,
    ClipboardResponseSerializer,
    ClipboardCreateResponseSerializer,
)
from clipboard.services import (
    ClipboardService,
    ClipboardNotFoundError,
    ClipboardExpiredError,
    ClipboardPasswordError,
)
from clipboard.throttles import ClipboardCreateThrottle, ClipboardRetrieveThrottle
from clipboard.permissions import IsOwnerOrReadOnly
from clipboard.utils import get_client_ip, get_user_device, generate_qr_code, get_share_url

from rest_framework.parsers import MultiPartParser, FormParser, JSONParser

logger = logging.getLogger(__name__)


class ClipboardCreateView(APIView):
    """
    POST /api/clipboard/create/

    Create a new clipboard entry (supports text content and/or file uploads).

    Request body (multipart/form-data or application/json):
      - content: text content (optional if file is provided)
      - expiry_minutes: expiry time (default: 60)
      - delete_after_read: boolean (default: false)
      - password: password protection (optional)
      - file: file or image upload (optional, max 5 MB)

    Response:
      {
        "clipboard": { ...clipboard fields... },
        "share_url": "http://127.0.0.1:8000/r/A91KXT/",
        "qr_code_data_uri": "data:image/svg+xml;base64,...",
        "message": "Clipboard created successfully."
      }
    """
    throttle_classes = [ClipboardCreateThrottle]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    @extend_schema(
        request=ClipboardCreateSerializer,
        responses={201: ClipboardCreateResponseSerializer},
        summary='Create a new clipboard',
        description=(
            'Creates a new clipboard entry (optionally with an uploaded file) and returns the share code, '
            'QR code image, and share URL.'
        ),
        tags=['clipboard'],
    )
    def post(self, request, *args, **kwargs):
        serializer = ClipboardCreateSerializer(data=request.data)

        if not serializer.is_valid():
            return Response(
                {'errors': serializer.errors},
                status=status.HTTP_400_BAD_REQUEST
            )

        validated_data = serializer.validated_data

        try:
            result = ClipboardService.create(
                content=validated_data.get('content', ''),
                expiry_minutes=int(validated_data.get('expiry_minutes', 60)),
                delete_after_read=validated_data.get('delete_after_read', False),
                password=validated_data.get('password', ''),
                ip_address=get_client_ip(request),
                device=get_user_device(request),
                user=request.user if request.user.is_authenticated else None,
                file=validated_data.get('file', None),
            )
        except RuntimeError as e:
            logger.error("Failed to create clipboard: %s", e)
            return Response(
                {'error': 'Failed to generate a unique code. Please try again.'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

        clipboard_data = ClipboardResponseSerializer(result['clipboard']).data

        return Response(
            {
                'clipboard': clipboard_data,
                'share_url': result['share_url'],
                'qr_code_data_uri': result['qr_code_data_uri'],
                'message': 'Clipboard created successfully.',
            },
            status=status.HTTP_201_CREATED
        )


class ClipboardDetailView(APIView):
    """
    GET    /api/clipboard/<code>/  → Retrieve clipboard content
    DELETE /api/clipboard/<code>/  → Delete clipboard
    PATCH  /api/clipboard/<code>/  → Update clipboard
    """
    permission_classes = [IsOwnerOrReadOnly]
    throttle_classes = [ClipboardRetrieveThrottle]

    def _get_clipboard_or_404(self, code: str):
        """Helper to fetch clipboard or return None if not found."""
        from clipboard.models import Clipboard
        try:
            return Clipboard.objects.get(code=code.upper())
        except Clipboard.DoesNotExist:
            return None

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name='code',
                description='6-8 character clipboard share code',
                required=True,
                type=str,
                location=OpenApiParameter.PATH,
            ),
            OpenApiParameter(
                name='password',
                description='Password for protected clipboards',
                required=False,
                type=str,
                location=OpenApiParameter.QUERY,
            ),
        ],
        responses={
            200: ClipboardResponseSerializer,
            404: {'description': 'Clipboard not found or expired'},
            403: {'description': 'Incorrect password'},
        },
        summary='Retrieve clipboard by code',
        description=(
            'Fetch clipboard content by its share code. '
            'Handles expiry checks and password verification. '
            'If delete_after_read=true, the clipboard is deleted after this call.'
        ),
        tags=['clipboard'],
    )
    def get(self, request, code: str, *args, **kwargs):
        """Retrieve a clipboard by code."""
        # Get password from query param or request body
        password = request.query_params.get('password', '') or request.data.get('password', '')

        try:
            clipboard = ClipboardService.retrieve(code=code, password=password)
        except ClipboardNotFoundError:
            return Response(
                {'error': 'Clipboard not found. It may have been deleted or never existed.'},
                status=status.HTTP_404_NOT_FOUND
            )
        except ClipboardExpiredError:
            return Response(
                {'error': 'This clipboard has expired and is no longer available.'},
                status=status.HTTP_410_GONE
            )
        except ClipboardPasswordError as e:
            return Response(
                {'error': str(e), 'password_required': True},
                status=status.HTTP_403_FORBIDDEN
            )

        # Generate fresh QR code for the response
        share_url = get_share_url(clipboard.code)
        qr_code_data_uri = generate_qr_code(share_url)

        return Response({
            'clipboard': ClipboardResponseSerializer(clipboard).data,
            'share_url': share_url,
            'qr_code_data_uri': qr_code_data_uri,
        })

    @extend_schema(
        request=ClipboardUpdateSerializer,
        responses={200: ClipboardResponseSerializer},
        summary='Update clipboard',
        description='Update content, expiry, or settings of an existing clipboard.',
        tags=['clipboard'],
    )
    def patch(self, request, code: str, *args, **kwargs):
        """Update a clipboard."""
        clipboard = self._get_clipboard_or_404(code)
        if not clipboard:
            return Response(
                {'error': 'Clipboard not found.'},
                status=status.HTTP_404_NOT_FOUND
            )

        # Check object-level permission
        self.check_object_permissions(request, clipboard)

        serializer = ClipboardUpdateSerializer(data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(
                {'errors': serializer.errors},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            updated = ClipboardService.update(code=code, data=serializer.validated_data)
        except ClipboardNotFoundError:
            return Response(
                {'error': 'Clipboard not found.'},
                status=status.HTTP_404_NOT_FOUND
            )

        return Response(ClipboardResponseSerializer(updated).data)

    @extend_schema(
        summary='Delete clipboard',
        description='Permanently delete a clipboard by its code.',
        responses={204: None, 404: {'description': 'Not found'}},
        tags=['clipboard'],
    )
    def delete(self, request, code: str, *args, **kwargs):
        """Delete a clipboard."""
        clipboard = self._get_clipboard_or_404(code)
        if not clipboard:
            return Response(
                {'error': 'Clipboard not found.'},
                status=status.HTTP_404_NOT_FOUND
            )

        # Check object-level permission
        self.check_object_permissions(request, clipboard)

        deleted = ClipboardService.delete(code=code)
        if deleted:
            return Response(status=status.HTTP_204_NO_CONTENT)
        return Response(
            {'error': 'Clipboard not found.'},
            status=status.HTTP_404_NOT_FOUND
        )


from clipboard.serializers import FeedbackSerializer
from clipboard.services import FeedbackService

class FeedbackCreateView(APIView):
    """
    POST /api/feedback/

    Submit feedback which will be displayed in the Django Admin panel.
    """
    @extend_schema(
        request=FeedbackSerializer,
        responses={201: FeedbackSerializer},
        summary='Submit user feedback',
        description='Submit feedback which is stored and visible in the admin panel.',
        tags=['feedback'],
    )
    def post(self, request, *args, **kwargs):
        serializer = FeedbackSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {'errors': serializer.errors},
                status=status.HTTP_400_BAD_REQUEST
            )

        validated_data = serializer.validated_data

        try:
            feedback = FeedbackService.create(
                name=validated_data['name'],
                email=validated_data['email'],
                subject=validated_data['subject'],
                message=validated_data['message'],
                ip_address=get_client_ip(request),
            )
        except Exception as e:
            logger.error("Failed to create feedback: %s", e)
            return Response(
                {'error': 'An unexpected error occurred. Please try again.'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

        return Response(FeedbackSerializer(feedback).data, status=status.HTTP_201_CREATED)
