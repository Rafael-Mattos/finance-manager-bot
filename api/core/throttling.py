from django.contrib import admin
from django.http import HttpResponse
from rest_framework.throttling import SimpleRateThrottle


class LoginRateThrottle(SimpleRateThrottle):
    """Limita as tentativas de login por IP, somando a API e o admin."""
    scope = 'login'

    def get_cache_key(self, request, view):
        return self.cache_format % {
            'scope': self.scope,
            'ident': self.get_ident(request)
        }


def throttled_admin_login(request):
    if request.method == 'POST' and not LoginRateThrottle().allow_request(request, None):
        return HttpResponse('Muitas tentativas de login. Aguarde um minuto.', status=429)

    return admin.site.login(request)
