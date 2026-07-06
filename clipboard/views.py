"""
clipboard/views.py
===================
Django template-based views for the ClipShare frontend.

Views:
  - HomeView       : GET/POST / — Homepage with send form
  - ResultView     : GET /result/<code>/ — Show code, QR, share link
  - ReceiveView    : GET /receive/ — Enter code to receive
  - QRScanView     : GET /r/<code>/ — Auto-fetch and display clipboard
"""

import logging
from django.shortcuts import render, redirect
from django.views import View
from django.contrib import messages
from django.http import HttpResponse, JsonResponse
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from django.contrib.auth import login as auth_login, logout as auth_logout
from django.contrib.auth.models import User
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm

from clipboard.services import (
    ClipboardService,
    ClipboardNotFoundError,
    ClipboardExpiredError,
    ClipboardPasswordError,
    FeedbackService,
)
from clipboard.serializers import ClipboardCreateSerializer
from clipboard.utils import get_client_ip, get_user_device, get_share_url, generate_qr_code
from clipboard.models import Clipboard

logger = logging.getLogger(__name__)


class HubHomeView(View):
    """
    GET / — Tool Hub Homepage listing all available utilities.
    """
    template_name = 'clipboard/hub.html'

    def get(self, request):
        return render(request, self.template_name, {
            'page_title': 'easedtool — The Ultimate Online Developer & File Utility Box',
        })


class ImageCompressorView(View):
    """
    GET /tools/image-compressor/ — Image compressor tool.
    """
    template_name = 'clipboard/image_compressor.html'

    def get(self, request):
        return render(request, self.template_name, {
            'page_title': 'easedtool — Client-Side Image Compressor',
        })


class PdfConverterView(View):
    """
    GET /tools/pdf-converter/ — PDF converter tool.
    """
    template_name = 'clipboard/pdf_converter.html'

    def get(self, request):
        return render(request, self.template_name, {
            'page_title': 'easedtool — Client-Side PDF Converter',
        })


class QrGeneratorView(View):
    """
    GET /tools/qr-generator/ — QR Code generator tool.
    """
    template_name = 'clipboard/qr_generator.html'

    def get(self, request):
        return render(request, self.template_name, {
            'page_title': 'easedtool — Client-Side QR Code Generator',
        })


class HomeView(View):
    """
    GET  / — Display the clipboard submission form.
    POST / — Process clipboard creation and redirect to result page.
    """
    template_name = 'clipboard/home.html'

    @method_decorator(ensure_csrf_cookie)
    def get(self, request):
        """Show the homepage with the paste form."""
        # Pass expiry choices to template
        expiry_choices = Clipboard.EXPIRY_CHOICES
        return render(request, self.template_name, {
            'expiry_choices': expiry_choices,
            'page_title': 'easedtool — Instant Clipboard & File Sharing',
        })

    def post(self, request):
        """Handle clipboard creation from the HTML form."""
        data = {
            'content': request.POST.get('content', ''),
            'expiry_minutes': request.POST.get('expiry_minutes', 60),
            'delete_after_read': request.POST.get('delete_after_read') == 'on',
            'password': request.POST.get('password', ''),
        }
        if request.FILES.get('file'):
            data['file'] = request.FILES.get('file')

        # Validate via serializer
        serializer = ClipboardCreateSerializer(data=data)
        if not serializer.is_valid():
            # Re-render form with errors
            error_msgs = []
            for field, errors in serializer.errors.items():
                for err in errors:
                    error_msgs.append(f"{field}: {err}")

            return render(request, self.template_name, {
                'expiry_choices': Clipboard.EXPIRY_CHOICES,
                'errors': error_msgs,
                'form_data': data,
                'page_title': 'easedtool — Instant Clipboard & File Sharing',
            })

        validated = serializer.validated_data

        try:
            result = ClipboardService.create(
                content=validated.get('content', ''),
                expiry_minutes=int(validated.get('expiry_minutes', 60)),
                delete_after_read=validated.get('delete_after_read', False),
                password=validated.get('password', ''),
                ip_address=get_client_ip(request),
                device=get_user_device(request),
                user=request.user if request.user.is_authenticated else None,
                file=validated.get('file', None),
            )
        except Exception as e:
            logger.error("Error creating clipboard: %s", e)
            messages.error(request, 'An unexpected error occurred. Please try again.')
            return redirect('clipboard:home')

        # Redirect to result page with the code
        return redirect('clipboard:result', code=result['clipboard'].code)


class ResultView(View):
    """
    GET /result/<code>/

    Shows the result page after creating a clipboard:
      - The share code
      - The QR code image (base64 embedded)
      - The share URL
      - Copy buttons
    """
    template_name = 'clipboard/result.html'

    def get(self, request, code: str):
        """Display the result page for a created clipboard."""
        try:
            clipboard = Clipboard.objects.get(code=code.upper())
        except Clipboard.DoesNotExist:
            messages.error(request, 'Clipboard not found.')
            return redirect('clipboard:home')

        share_url = get_share_url(clipboard.code)
        qr_code_data_uri = generate_qr_code(share_url)

        return render(request, self.template_name, {
            'clipboard': clipboard,
            'share_url': share_url,
            'qr_code_data_uri': qr_code_data_uri,
            'page_title': f'easedtool — Code {clipboard.code}',
        })


class ReceiveView(View):
    """
    GET  /receive/ — Display form to enter a clipboard code.
    POST /receive/ — Process code entry and redirect to view page.
    """
    template_name = 'clipboard/receive.html'

    def get(self, request):
        """Show the receiver form."""
        return render(request, self.template_name, {
            'page_title': 'easedtool — Receive Clipboard',
        })

    def post(self, request):
        """Process code entry and redirect to the QR scan view."""
        code = request.POST.get('code', '').strip().upper()

        if not code:
            return render(request, self.template_name, {
                'error': 'Please enter a clipboard code.',
                'page_title': 'easedtool — Receive Clipboard',
            })

        # Redirect to the QR scan view which handles display
        return redirect('clipboard:qr_scan', code=code)


class QRScanView(View):
    """
    GET /r/<code>/

    The primary receiver page — accessed via:
      - Scanning the QR code
      - Sharing the URL directly
      - Entering the code on the receive page

    Automatically fetches and displays clipboard content.
    Handles password-protected clipboards with a prompt.
    """
    template_name = 'clipboard/view.html'

    def get(self, request, code: str):
        """Fetch and display clipboard content."""
        password = request.GET.get('password', '')
        return self._display_clipboard(request, code, password)

    def post(self, request, code: str):
        """Handle password submission for protected clipboards."""
        password = request.POST.get('password', '')
        return self._display_clipboard(request, code, password)

    def _display_clipboard(self, request, code: str, password: str = ''):
        """Shared logic for GET and POST."""
        try:
            clipboard = ClipboardService.retrieve(
                code=code.upper(),
                password=password,
            )
        except ClipboardNotFoundError:
            return render(request, self.template_name, {
                'error': 'Clipboard not found. It may have been deleted or never existed.',
                'code': code.upper(),
                'page_title': 'easedtool — Not Found',
            })
        except ClipboardExpiredError:
            return render(request, self.template_name, {
                'error': 'This clipboard has expired and is no longer available.',
                'code': code.upper(),
                'page_title': 'easedtool — Expired',
            })
        except ClipboardPasswordError as e:
            # Show password prompt
            return render(request, self.template_name, {
                'password_required': True,
                'password_error': str(e) if password else None,
                'code': code.upper(),
                'page_title': 'easedtool — Password Required',
            })

        share_url = get_share_url(clipboard.code)

        return render(request, self.template_name, {
            'clipboard': clipboard,
            'share_url': share_url,
            'page_title': f'easedtool — Clipboard {clipboard.code}',
        })


class DownloadClipboardView(View):
    """
    GET /download/<code>/<format>/

    Download clipboard content as TXT or JSON.
    Formats: txt, json
    """

    def get(self, request, code: str, fmt: str = 'txt'):
        """Download clipboard content."""
        try:
            clipboard = ClipboardService.retrieve(
                code=code.upper(),
                password=request.GET.get('password', ''),
            )
        except (ClipboardNotFoundError, ClipboardExpiredError, ClipboardPasswordError):
            return HttpResponse('Clipboard not accessible.', status=404)

        if fmt == 'json':
            import json
            data = {
                'code': clipboard.code,
                'content': clipboard.content,
                'created_at': clipboard.created_at.isoformat(),
                'expires_at': clipboard.expires_at.isoformat() if clipboard.expires_at else None,
                'views': clipboard.views,
            }
            response = HttpResponse(
                json.dumps(data, indent=2),
                content_type='application/json'
            )
            response['Content-Disposition'] = f'attachment; filename="clipboard_{code}.json"'
        else:
            # Default: plain text
            response = HttpResponse(
                clipboard.content,
                content_type='text/plain; charset=utf-8'
            )
            response['Content-Disposition'] = f'attachment; filename="clipboard_{code}.txt"'

        return response


# ══════════════════════════════════════════════════════════════
# USER AUTHENTICATION & FUNCTIONS
# ══════════════════════════════════════════════════════════════

class RegisterView(View):
    """
    GET  /register/ — Display registration form.
    POST /register/ — Handle user signup.
    """
    template_name = 'registration/register.html'

    def get(self, request):
        if request.user.is_authenticated:
            return redirect('clipboard:dashboard')
        form = UserCreationForm()
        return render(request, self.template_name, {
            'form': form,
            'page_title': 'easedtool — Create Account',
        })

    def post(self, request):
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            auth_login(request, user)
            messages.success(request, 'Account created successfully! Welcome to easedtool.')
            return redirect('clipboard:dashboard')
        return render(request, self.template_name, {
            'form': form,
            'page_title': 'easedtool — Create Account',
        })


class LoginView(View):
    """
    GET  /login/ — Display login form.
    POST /login/ — Authenticate user.
    """
    template_name = 'registration/login.html'

    def get(self, request):
        if request.user.is_authenticated:
            return redirect('clipboard:dashboard')
        form = AuthenticationForm()
        return render(request, self.template_name, {
            'form': form,
            'page_title': 'easedtool — Log In',
        })

    def post(self, request):
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            auth_login(request, user)
            messages.success(request, f'Welcome back, {user.username}!')
            return redirect('clipboard:dashboard')
        return render(request, self.template_name, {
            'form': form,
            'page_title': 'easedtool — Log In',
        })


class LogoutView(View):
    """
    GET /logout/ — Log the user out.
    """
    def get(self, request):
        auth_logout(request)
        messages.info(request, 'You have been logged out.')
        return redirect('clipboard:home')


class DashboardView(LoginRequiredMixin, View):
    """
    GET /dashboard/ — Logged-in user's profile and clipboard history metrics.
    """
    template_name = 'clipboard/dashboard.html'
    login_url = 'clipboard:login'

    def get(self, request):
        clipboards = Clipboard.objects.filter(
            user=request.user
        ).order_by('-created_at')

        total_clipboards = clipboards.count()
        # Calculate sum of views
        from django.db.models import Sum
        total_views = clipboards.aggregate(Sum('views'))['views__sum'] or 0

        return render(request, self.template_name, {
            'clipboards': clipboards[:50],  # show last 50
            'total_clipboards': total_clipboards,
            'total_views': total_views,
            'page_title': 'easedtool — My Dashboard',
        })


# ══════════════════════════════════════════════════════════════
# DEVELOPER BIO PAGE
# ══════════════════════════════════════════════════════════════

class DeveloperPageView(View):
    """
    GET /developer/ — Display developer portfolio / bio page.
    """
    template_name = 'clipboard/developer.html'

    def get(self, request):
        return render(request, self.template_name, {
            'page_title': 'easedtool — Meet the Developer',
        })


# ══════════════════════════════════════════════════════════════
# FEEDBACK SYSTEM
# ══════════════════════════════════════════════════════════════

class FeedbackPageView(View):
    """
    GET  /feedback/ — Show feedback form.
    POST /feedback/ — Create a new feedback entry.
    """
    template_name = 'clipboard/feedback.html'

    def get(self, request):
        return render(request, self.template_name, {
            'page_title': 'easedtool — Share Feedback',
        })

    def post(self, request):
        name = request.POST.get('name', '').strip()
        email = request.POST.get('email', '').strip()
        subject = request.POST.get('subject', '').strip()
        message = request.POST.get('message', '').strip()

        if not name or not email or not subject or not message:
            return render(request, self.template_name, {
                'error': 'All fields are required.',
                'page_title': 'easedtool — Share Feedback',
                'form_data': request.POST,
            })

        try:
            FeedbackService.create(
                name=name,
                email=email,
                subject=subject,
                message=message,
                ip_address=get_client_ip(request),
            )
            messages.success(request, 'Thank you for your feedback! It has been received.')
            return redirect('clipboard:home')
        except Exception as e:
            logger.error("Failed to save feedback: %s", e)
            return render(request, self.template_name, {
                'error': 'An unexpected error occurred. Please try again.',
                'page_title': 'easedtool — Share Feedback',
                'form_data': request.POST,
            })
