"""Restricted Google Play reviewer downloads; never placed in static/media storage."""
import base64
import hashlib
import hmac
import json
from pathlib import Path

from django.http import FileResponse, HttpResponse
from django.views.decorators.http import require_safe

PRIVATE_ROOT = Path('/home/nope/quvoretro-review-access/clock-v1')
FILES = {
    'quvoretro-phone-0.2.2-code10.apk': 'application/vnd.android.package-archive',
    'quvoretro-wear-0.2.2-code9.apk': 'application/vnd.android.package-archive',
}


def protect(response):
    response['Cache-Control'] = 'private, no-store, max-age=0'
    response['X-Robots-Tag'] = 'noindex, nofollow, noarchive'
    response['X-Content-Type-Options'] = 'nosniff'
    response['Referrer-Policy'] = 'no-referrer'
    response['X-Frame-Options'] = 'DENY'
    response['Vary'] = 'Authorization'
    return response


@require_safe
def clock_review(request, filename=None):
    # Verified nginx overwrites X-Forwarded-Proto; Gunicorn only uses a Unix socket.
    # In particular, the server's separate HTTP port 6969 must not accept credentials.
    if not (request.is_secure() or request.META.get('HTTP_X_FORWARDED_PROTO') == 'https'):
        return protect(HttpResponse('HTTPS is required.', status=403))
    try:
        config = json.loads((PRIVATE_ROOT / 'auth.json').read_text())
        scheme, encoded = request.META.get('HTTP_AUTHORIZATION', '').split(' ', 1)
        if scheme.lower() != 'basic':
            raise ValueError('Expected Basic authentication')
        decoded = base64.b64decode(encoded, validate=True).decode('utf-8')
        username, password = decoded.split(':', 1)
        # The password is a random 256-bit secret, not a human-chosen password.
        valid = hmac.compare_digest(username, config['username']) & hmac.compare_digest(
            hashlib.sha256(password.encode()).hexdigest(), config['passwordSha256'])
    except (ValueError, UnicodeError, OSError, KeyError):
        valid = False
    if not valid:
        response = protect(HttpResponse('Google Play reviewer credentials required.', status=401))
        response['WWW-Authenticate'] = 'Basic realm="QuvoRetro Clock review", charset="UTF-8"'
        return response
    if filename is None:
        response = FileResponse((PRIVATE_ROOT / 'reviewer.html').open('rb'), content_type='text/html; charset=utf-8')
    elif filename in FILES:
        response = FileResponse((PRIVATE_ROOT / filename).open('rb'), as_attachment=True,
                                filename=filename, content_type=FILES[filename])
    else:
        response = HttpResponse('Not found.', status=404)
    return protect(response)
