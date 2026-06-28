"""
clipboard/serializers.py
=========================
DRF serializers for clipboard API endpoints.

Serializers:
  - ClipboardCreateSerializer   : POST /api/clipboard/create/
  - ClipboardRetrieveSerializer : GET  /api/clipboard/<code>/
  - ClipboardUpdateSerializer   : PATCH /api/clipboard/<code>/
  - ClipboardResponseSerializer : Outbound representation (includes share_url, qr)
"""

import logging
from rest_framework import serializers
from clipboard.models import Clipboard
from clipboard.validators import validate_content_size, validate_password_not_empty, validate_file_size
from clipboard.models import Feedback

logger = logging.getLogger(__name__)


class ClipboardCreateSerializer(serializers.Serializer):
    """
    Serializer for creating a new clipboard.

    Fields accepted from client:
      - content           : Optional (if file provided). The text to store.
      - expiry_minutes    : Optional. 0 = never expire.
      - delete_after_read : Optional. Defaults to False.
      - password          : Optional. Plaintext (will be hashed by service).
      - file              : Optional (if content provided). File/image to transfer.
    """
    content = serializers.CharField(
        required=False,
        allow_blank=True,
        trim_whitespace=False,
        validators=[validate_content_size],
        help_text='Clipboard text content (max 1 MB)',
    )
    expiry_minutes = serializers.ChoiceField(
        choices=[
            (5,    '5 Minutes'),
            (10,   '10 Minutes'),
            (30,   '30 Minutes'),
            (60,   '1 Hour'),
            (1440, '1 Day'),
            (0,    'Never'),
        ],
        default=60,
        required=False,
        help_text='How long the clipboard should be valid (0 = never expire)',
    )
    delete_after_read = serializers.BooleanField(
        default=False,
        required=False,
        help_text='If true, clipboard is deleted after first read',
    )
    password = serializers.CharField(
        required=False,
        allow_blank=True,
        default='',
        write_only=True,    # Never return the password in responses
        validators=[validate_password_not_empty],
        help_text='Optional password to protect this clipboard',
    )
    file = serializers.FileField(
        required=False,
        allow_null=True,
        validators=[validate_file_size],
        help_text='Optional file or image upload (max 5 MB)',
    )

    def validate_expiry_minutes(self, value):
        """Ensure expiry_minutes is a valid non-negative integer."""
        try:
            value = int(value)
        except (TypeError, ValueError):
            raise serializers.ValidationError('expiry_minutes must be an integer.')
        if value < 0:
            raise serializers.ValidationError('expiry_minutes cannot be negative.')
        return value

    def validate(self, attrs):
        content = attrs.get('content', '')
        file = attrs.get('file', None)
        if not content and not file:
            raise serializers.ValidationError('You must provide either text content or a file/image.')
        return attrs


class ClipboardRetrieveSerializer(serializers.Serializer):
    """
    Serializer for retrieving a clipboard (handles password submission).
    Used when a GET request includes a password query param.
    """
    password = serializers.CharField(
        required=False,
        allow_blank=True,
        default='',
        write_only=True,
        help_text='Password for protected clipboards',
    )


class ClipboardUpdateSerializer(serializers.Serializer):
    """
    Serializer for PATCH updates to an existing clipboard.
    All fields are optional.
    """
    content = serializers.CharField(
        required=False,
        allow_blank=False,
        trim_whitespace=False,
        validators=[validate_content_size],
    )
    expiry_minutes = serializers.ChoiceField(
        choices=[
            (5,    '5 Minutes'),
            (10,   '10 Minutes'),
            (30,   '30 Minutes'),
            (60,   '1 Hour'),
            (1440, '1 Day'),
            (0,    'Never'),
        ],
        required=False,
    )
    delete_after_read = serializers.BooleanField(required=False)
    password = serializers.CharField(
        required=False,
        allow_blank=True,
        write_only=True,
        validators=[validate_password_not_empty],
    )


class ClipboardResponseSerializer(serializers.ModelSerializer):
    """
    Serializer for outbound clipboard representations.
    Used to serialize Clipboard model instances for API responses.

    Includes computed fields: is_expired, is_password_protected.
    Password hash is never exposed.
    """
    is_expired = serializers.SerializerMethodField()
    is_password_protected = serializers.SerializerMethodField()
    share_url = serializers.SerializerMethodField()
    is_image = serializers.SerializerMethodField()
    has_file = serializers.SerializerMethodField()

    class Meta:
        model = Clipboard
        fields = [
            'id',
            'code',
            'content',
            'file',
            'file_name',
            'file_size',
            'views',
            'created_at',
            'expires_at',
            'delete_after_read',
            'is_expired',
            'is_password_protected',
            'is_image',
            'has_file',
            'share_url',
        ]
        read_only_fields = fields   # All fields are read-only in this serializer

    def get_is_expired(self, obj: Clipboard) -> bool:
        return obj.is_expired()

    def get_is_password_protected(self, obj: Clipboard) -> bool:
        return obj.is_password_protected()

    def get_is_image(self, obj: Clipboard) -> bool:
        return obj.is_image()

    def get_has_file(self, obj: Clipboard) -> bool:
        return obj.has_file()

    def get_share_url(self, obj: Clipboard) -> str:
        from clipboard.utils import get_share_url
        return get_share_url(obj.code)


class ClipboardCreateResponseSerializer(serializers.Serializer):
    """
    Response serializer for clipboard creation.
    Includes QR code data URI and share URL.
    """
    clipboard = ClipboardResponseSerializer(read_only=True)
    share_url = serializers.URLField(read_only=True)
    qr_code_data_uri = serializers.CharField(read_only=True)
    message = serializers.CharField(read_only=True, default='Clipboard created successfully.')


class FeedbackSerializer(serializers.ModelSerializer):
    """
    Serializer for the Feedback model.
    """
    class Meta:
        model = Feedback
        fields = ['id', 'name', 'email', 'subject', 'message', 'created_at']
        read_only_fields = ['id', 'created_at']
