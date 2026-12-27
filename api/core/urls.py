"""
URL configuration for core project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from django.views.generic import RedirectView
from rest_framework_simplejwt import views as jwt_views

from core.throttling import LoginRateThrottle, throttled_admin_login

urlpatterns = [
    path('', RedirectView.as_view(pattern_name='finance_summary')),
    path('resumo/', include('dashboard.urls')),

    path('admin/login/', throttled_admin_login),
    path('admin/', admin.site.urls),

    path('api/v1/', include('transactions.urls')),
    path(
        'api/v1/token/',
        jwt_views.TokenObtainPairView.as_view(throttle_classes=[LoginRateThrottle]),
        name='token_obtain_pair'
    ),
    path('api/v1/token/refresh/', jwt_views.TokenRefreshView.as_view(), name='token_refresh'),
    path('api/v1/token/verify/', jwt_views.TokenVerifyView.as_view(), name='token_verify'),  # Verifica validade access token e refresh token
]
