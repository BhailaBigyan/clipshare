/**
 * ClipShare — main.js
 * ====================
 * Global JavaScript utilities:
 *   - Dark / Light theme toggle + persistence
 *   - Character counter for textarea
 *   - Copy to clipboard utility
 *   - Toast notification system
 *   - Markdown preview (simple renderer)
 *   - Navbar scroll behavior
 */

'use strict';

// ══════════════════════════════════════════════════════════════
// THEME MANAGEMENT
// ══════════════════════════════════════════════════════════════

const THEME_KEY = 'clipshare_theme';

/**
 * Apply a theme ('dark' | 'light') to the document root.
 * @param {string} theme
 */
function applyTheme(theme) {
  document.documentElement.setAttribute('data-theme', theme);
  localStorage.setItem(THEME_KEY, theme);

  const icon = document.getElementById('themeIcon');
  if (icon) {
    icon.className = theme === 'dark' ? 'bi bi-moon-stars-fill' : 'bi bi-sun-fill';
  }
}

/** Initialize theme from localStorage or system preference. */
function initTheme() {
  const saved = localStorage.getItem(THEME_KEY);
  if (saved) {
    applyTheme(saved);
    return;
  }
  // Detect system preference
  const prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
  applyTheme(prefersDark ? 'dark' : 'light');
}

// Theme toggle button
document.addEventListener('DOMContentLoaded', () => {
  initTheme();

  document.getElementById('themeToggle')?.addEventListener('click', () => {
    const current = document.documentElement.getAttribute('data-theme') || 'dark';
    applyTheme(current === 'dark' ? 'light' : 'dark');
  });
});


// ══════════════════════════════════════════════════════════════
// TOAST NOTIFICATION SYSTEM
// ══════════════════════════════════════════════════════════════

/** Create the toast container if it doesn't exist. */
function getToastContainer() {
  let container = document.getElementById('toastContainerCustom');
  if (!container) {
    container = document.createElement('div');
    container.id = 'toastContainerCustom';
    container.className = 'toast-container-custom';
    document.body.appendChild(container);
  }
  return container;
}

/**
 * Show a toast notification.
 * @param {string} message  - Text to display
 * @param {string} type     - 'success' | 'danger' | 'info' | 'warning'
 * @param {number} duration - Duration in ms (default: 3500)
 */
function showToast(message, type = 'info', duration = 3500) {
  const container = getToastContainer();

  const icons = {
    success: 'bi-check-circle-fill',
    danger:  'bi-x-circle-fill',
    info:    'bi-info-circle-fill',
    warning: 'bi-exclamation-triangle-fill',
  };

  const toast = document.createElement('div');
  toast.className = `toast-custom toast-${type}`;
  toast.innerHTML = `
    <i class="bi ${icons[type] || icons.info} toast-icon-${type} flex-shrink-0"></i>
    <span>${message}</span>
  `;

  container.appendChild(toast);

  // Auto-remove after duration
  const removeToast = () => {
    toast.style.opacity = '0';
    toast.style.transform = 'translateX(20px)';
    toast.style.transition = 'all 0.3s ease';
    setTimeout(() => toast.remove(), 300);
  };

  setTimeout(removeToast, duration);
  toast.addEventListener('click', removeToast);
}

// Make showToast globally available
window.showToast = showToast;


// ══════════════════════════════════════════════════════════════
// COPY TO CLIPBOARD UTILITY
// ══════════════════════════════════════════════════════════════

/**
 * Copy text to clipboard and update button state.
 * @param {string} text        - Text to copy
 * @param {string} btnId       - ID of the button to update
 * @param {string} successMsg  - Toast message on success
 */
function copyToClipboard(text, btnId, successMsg = 'Copied!') {
  if (!text) return;

  navigator.clipboard.writeText(text).then(() => {
    const btn = document.getElementById(btnId);
    if (btn) {
      const originalHTML = btn.innerHTML;
      btn.innerHTML = '<i class="bi bi-check2 me-2"></i> Copied!';
      btn.classList.add('copied');
      setTimeout(() => {
        btn.innerHTML = originalHTML;
        btn.classList.remove('copied');
      }, 2500);
    }
    showToast(successMsg, 'success');
  }).catch(() => {
    // Fallback for older browsers
    try {
      const el = document.createElement('textarea');
      el.value = text;
      el.style.position = 'absolute';
      el.style.left = '-9999px';
      document.body.appendChild(el);
      el.select();
      document.execCommand('copy');
      document.body.removeChild(el);
      showToast(successMsg, 'success');
    } catch (e) {
      showToast('Copy failed — please copy manually.', 'danger');
    }
  });
}

// Make copyToClipboard globally available
window.copyToClipboard = copyToClipboard;


// ══════════════════════════════════════════════════════════════
// CHARACTER COUNTER
// ══════════════════════════════════════════════════════════════

document.addEventListener('DOMContentLoaded', () => {
  const textarea = document.getElementById('content');
  const counter  = document.getElementById('charCounter');

  if (!textarea || !counter) return;

  const MAX = 1048576; // 1 MB in chars (approx)

  function updateCounter() {
    const len = textarea.value.length;
    const formatted = len.toLocaleString();
    counter.textContent = `${formatted} / 1,048,576 chars`;

    // Color warning thresholds
    counter.classList.remove('warning', 'danger');
    if (len > MAX * 0.9) {
      counter.classList.add('danger');
    } else if (len > MAX * 0.7) {
      counter.classList.add('warning');
    }
  }

  textarea.addEventListener('input', updateCounter);
  updateCounter(); // Initial call (in case form is pre-filled)
});


// ══════════════════════════════════════════════════════════════
// MARKDOWN PREVIEW
// ══════════════════════════════════════════════════════════════

/**
 * Simple markdown-to-HTML renderer.
 * Supports: headers, bold, italic, code blocks, inline code,
 * blockquotes, unordered/ordered lists, and links.
 * @param {string} md - Markdown text
 * @returns {string} - HTML string
 */
function renderMarkdown(md) {
  if (!md) return '';

  let html = md
    // Code blocks (must be before inline code)
    .replace(/```([\s\S]*?)```/gm, '<pre><code>$1</code></pre>')
    // Inline code
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    // Headers
    .replace(/^### (.+)$/gm, '<h3>$1</h3>')
    .replace(/^## (.+)$/gm, '<h2>$1</h2>')
    .replace(/^# (.+)$/gm, '<h1>$1</h1>')
    // Bold & Italic
    .replace(/\*\*\*(.+?)\*\*\*/g, '<strong><em>$1</em></strong>')
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/\*(.+?)\*/g, '<em>$1</em>')
    // Blockquotes
    .replace(/^> (.+)$/gm, '<blockquote>$1</blockquote>')
    // Unordered lists
    .replace(/^[\-\*] (.+)$/gm, '<li>$1</li>')
    // Ordered lists
    .replace(/^\d+\. (.+)$/gm, '<li>$1</li>')
    // Links
    .replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
    // Line breaks
    .replace(/\n\n/g, '</p><p>')
    .replace(/\n/g, '<br>');

  return `<p>${html}</p>`;
}

document.addEventListener('DOMContentLoaded', () => {
  const textarea = document.getElementById('content');
  const mdToggle = document.getElementById('markdownToggle');
  const mdPreview = document.getElementById('markdownPreview');
  const mdContent = document.getElementById('markdownContent');

  if (!mdToggle || !mdPreview || !mdContent) return;

  let previewActive = false;

  mdToggle.addEventListener('click', () => {
    previewActive = !previewActive;

    if (previewActive) {
      mdContent.innerHTML = renderMarkdown(textarea?.value || '');
      mdPreview.style.display = 'block';
      mdToggle.style.background = 'rgba(108, 99, 255, 0.2)';
      mdToggle.style.color = 'var(--accent-secondary)';

      // Update preview on input
      textarea?.addEventListener('input', updatePreview);
    } else {
      mdPreview.style.display = 'none';
      mdToggle.style.background = '';
      mdToggle.style.color = '';
      textarea?.removeEventListener('input', updatePreview);
    }
  });

  function updatePreview() {
    if (previewActive && mdContent) {
      mdContent.innerHTML = renderMarkdown(textarea?.value || '');
    }
  }
});


// ══════════════════════════════════════════════════════════════
// NAVBAR SCROLL BEHAVIOR
// ══════════════════════════════════════════════════════════════

document.addEventListener('DOMContentLoaded', () => {
  const navbar = document.getElementById('mainNav');
  if (!navbar) return;

  window.addEventListener('scroll', () => {
    if (window.scrollY > 10) {
      navbar.style.boxShadow = '0 4px 24px rgba(0, 0, 0, 0.3)';
    } else {
      navbar.style.boxShadow = '';
    }
  }, { passive: true });
});


// ══════════════════════════════════════════════════════════════
// AUTO-DISMISS ALERTS
// ══════════════════════════════════════════════════════════════

document.addEventListener('DOMContentLoaded', () => {
  // Auto-dismiss success alerts after 5 seconds
  document.querySelectorAll('.alert:not(.alert-danger)').forEach(alert => {
    setTimeout(() => {
      const bsAlert = bootstrap.Alert.getOrCreateInstance(alert);
      bsAlert?.close();
    }, 5000);
  });
});


// ══════════════════════════════════════════════════════════════
// COPY BUTTONS: Data-attribute driven
// ══════════════════════════════════════════════════════════════

document.addEventListener('DOMContentLoaded', () => {
  // Handle all [data-copy] buttons globally
  document.querySelectorAll('[data-copy]').forEach(btn => {
    btn.addEventListener('click', () => {
      const text = btn.getAttribute('data-copy');
      if (text) {
        const originalHTML = btn.innerHTML;
        navigator.clipboard.writeText(text).then(() => {
          btn.innerHTML = '<i class="bi bi-check2 me-2"></i> Copied!';
          btn.classList.add('copied');
          showToast('Copied to clipboard!', 'success');
          setTimeout(() => {
            btn.innerHTML = originalHTML;
            btn.classList.remove('copied');
          }, 2500);
        }).catch(() => showToast('Copy failed', 'danger'));
      }
    });
  });
});
