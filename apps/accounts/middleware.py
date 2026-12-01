from urllib.parse import urlsplit

from django.conf import settings
from django.http import HttpResponseRedirect


class CanonicalSignInMiddleware:
    """Create OAuth state and its session cookie on the registered callback host."""
    entry_points = {'/accounts/login/', '/accounts/register/', '/accounts/signup/', '/accounts/google/login/'}

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        origin = urlsplit(settings.PUBLIC_SITE_URL)
        if (request.method == 'GET' and request.path in self.entry_points and not settings.DEBUG
                and origin.scheme == 'https' and request.get_host() != origin.netloc):
            return HttpResponseRedirect(f'https://{origin.netloc}{request.get_full_path()}')
        return self.get_response(request)
