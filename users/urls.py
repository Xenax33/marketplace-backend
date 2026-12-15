from django.urls import path
from rest_framework_simplejwt.views import (
    TokenBlacklistView,
    TokenRefreshView,
)

from users.views import (
    LoginAPIView,
    LoginVerifyAPIView,
    SignupAPIView,
    SignupVerifyAPIView,
)

urlpatterns = [
    path('auth/signup/', SignupAPIView.as_view(), name='signup'),
    path(
        'auth/signup/verify/',
        SignupVerifyAPIView.as_view(),
        name='signup_verify',
    ),
    path('auth/login/', LoginAPIView.as_view(), name='login'),
    path(
        'auth/login/verify/',
        LoginVerifyAPIView.as_view(),
        name='login_verify',
    ),
    path(
        'auth/token/refresh/',
        TokenRefreshView.as_view(),
        name='token_refresh',
    ),
    path('auth/logout/', TokenBlacklistView.as_view(), name='logout'),
]
