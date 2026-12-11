import runpy

from django.conf import settings
from django.urls import reverse

from config import settings as settings_module


class TestApiDocs:
    def test_schema_is_served(self, client):
        response = client.get(reverse('schema'))

        assert response.status_code == 200
        assert response.content.startswith(b'openapi:')

    def test_swagger_ui_is_served(self, client):
        response = client.get(reverse('swagger_ui'))

        assert response.status_code == 200
        assert b'swagger-ui' in response.content


class TestSilkSettings:
    def test_requires_a_staff_login(self):
        assert settings.SILKY_AUTHENTICATION is True
        assert settings.SILKY_AUTHORISATION is True
        assert settings.LOGIN_URL == 'admin:login'

    def test_masks_credentials_in_recorded_requests(self):
        assert {'otp', 'access', 'refresh', 'password'} <= (
            settings.SILKY_SENSITIVE_KEYS
        )


class TestPasswordHashers:
    def test_tests_use_a_fast_password_hasher(self):
        assert settings.PASSWORD_HASHERS == [
            'django.contrib.auth.hashers.MD5PasswordHasher'
        ]

    def test_real_runs_keep_the_default_password_hasher(self, monkeypatch):
        monkeypatch.delenv('PYTEST_VERSION')

        real_settings = runpy.run_path(settings_module.__file__)

        assert real_settings['TESTING'] is False
        assert 'PASSWORD_HASHERS' not in real_settings
