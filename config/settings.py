import os
from datetime import timedelta
from pathlib import Path

import cloudinary
import environ

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(DEBUG=(bool, False))
environ.Env.read_env(BASE_DIR / '.env')

SECRET_KEY = env('SECRET_KEY')
DEBUG = env('DEBUG')
ALLOWED_HOSTS = env.list('ALLOWED_HOSTS', default=[])
TESTING = 'PYTEST_VERSION' in os.environ
DEV_TOOLS_ENABLED = DEBUG and not TESTING

DEFAULT_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
]
THIRD_PARTY_APPS = [
    'corsheaders',
    'django_countries',
    'django_filters',
    'drf_spectacular',
    'phonenumber_field',
    'rest_framework',
    'rest_framework_simplejwt.token_blacklist',
]
CUSTOM_APPS = [
    'cart',
    'chat',
    'core',
    'listings',
    'notifications',
    'orders',
    'payments',
    'reviews',
    'users',
]
INSTALLED_APPS = DEFAULT_APPS + THIRD_PARTY_APPS + CUSTOM_APPS

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

DEV_APPS = [
    'debug_toolbar',
    'silk',
]
DEV_MIDDLEWARE = [
    'debug_toolbar.middleware.DebugToolbarMiddleware',
    'silk.middleware.SilkyMiddleware',
]
LOGIN_URL = 'admin:login'
SILKY_AUTHENTICATION = True
SILKY_AUTHORISATION = True
SILKY_SENSITIVE_KEYS = {
    'access',
    'api',
    'key',
    'otp',
    'password',
    'refresh',
    'secret',
    'signature',
    'token',
    'username',
}
if DEV_TOOLS_ENABLED:
    INSTALLED_APPS += DEV_APPS
    MIDDLEWARE = DEV_MIDDLEWARE + MIDDLEWARE
    INTERNAL_IPS = ['127.0.0.1']


def silk_intercepts(request):
    # Silk adds an EXPLAIN query per query, which would inflate the
    # Debug Toolbar's counts on HTML pages, so it only profiles the API.
    return request.path.startswith('/api/')


SILKY_INTERCEPT_FUNC = silk_intercepts

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

DATABASES = {
    'default': env.db('DATABASE_URL'),
}

AUTH_USER_MODEL = 'users.User'

PASSWORD_VALIDATION = 'django.contrib.auth.password_validation'
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': f'{PASSWORD_VALIDATION}.UserAttributeSimilarityValidator'},
    {'NAME': f'{PASSWORD_VALIDATION}.MinimumLengthValidator'},
    {'NAME': f'{PASSWORD_VALIDATION}.CommonPasswordValidator'},
    {'NAME': f'{PASSWORD_VALIDATION}.NumericPasswordValidator'},
]

if TESTING:
    PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

PHONENUMBER_DB_FORMAT = 'E164'

CLOUDINARY_URL = env.url('CLOUDINARY_URL')
cloudinary.config(
    cloud_name=CLOUDINARY_URL.hostname,
    api_key=CLOUDINARY_URL.username,
    api_secret=CLOUDINARY_URL.password,
    secure=True,
)

CORS_ALLOWED_ORIGINS = env.list('CORS_ALLOWED_ORIGINS', default=[])

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'DEFAULT_PAGINATION_CLASS': (
        'rest_framework.pagination.PageNumberPagination'
    ),
    'PAGE_SIZE': 20,
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
}

SPECTACULAR_SETTINGS = {
    'TITLE': 'Marketplace API',
    'DESCRIPTION': 'REST API for an OLX-style marketplace.',
    'VERSION': '1.0.0',
    'SERVE_INCLUDE_SCHEMA': False,
    'COMPONENT_SPLIT_REQUEST': True,
    'ENUM_NAME_OVERRIDES': {
        'ListingStatusEnum': 'listings.models.Listing.Status',
        'ListingEditableStatusEnum': (
            'listings.serializers.EDITABLE_STATUS_CHOICES'
        ),
        'OrderStatusEnum': 'orders.models.Order.Status',
        'PaymentMethodEnum': 'payments.models.Payment.Method',
        'PaymentStatusEnum': 'payments.models.Payment.Status',
        'CartUnavailableReasonEnum': 'cart.models.CartItem.UnavailableReason',
        'NotificationTypeEnum': 'notifications.models.Notification.Type',
    },
}

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=30),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=7),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
    'TOKEN_REFRESH_SERIALIZER': (
        'users.serializers.ActiveUserTokenRefreshSerializer'
    ),
}

OTP_SENDER = 'users.otp_senders.ConsoleOTPSender'
OTP_LENGTH = 6
OTP_EXPIRY = timedelta(minutes=5)
OTP_MAX_ATTEMPTS = 5
OTP_RESEND_COOLDOWN = timedelta(seconds=60)

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {
        'console': {'class': 'logging.StreamHandler'},
    },
    'loggers': {
        'users': {'handlers': ['console'], 'level': 'INFO'},
    },
}
