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
    path('signup/', SignupAPIView.as_view(), name='signup'),
    path(
        'signup/verify/',
        SignupVerifyAPIView.as_view(),
        name='signup_verify',
    ),
    path('login/', LoginAPIView.as_view(), name='login'),
    path(
        'login/verify/',
        LoginVerifyAPIView.as_view(),
        name='login_verify',
    ),
    path(
        'token/refresh/',
        TokenRefreshView.as_view(),
        name='token_refresh',
    ),
    path('logout/', TokenBlacklistView.as_view(), name='logout'),
]
