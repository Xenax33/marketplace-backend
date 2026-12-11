from django.conf import settings
from django.urls import reverse


def test_schema_is_served(client):
    response = client.get(reverse('schema'))

    assert response.status_code == 200


def test_swagger_ui_is_served(client):
    response = client.get(reverse('swagger_ui'))

    assert response.status_code == 200


def test_silk_requires_a_staff_login():
    assert settings.SILKY_AUTHENTICATION is True
    assert settings.SILKY_AUTHORISATION is True
    assert settings.LOGIN_URL == 'admin:login'


def test_silk_masks_credentials_in_recorded_requests():
    assert {'otp', 'access', 'refresh', 'password'} <= (
        settings.SILKY_SENSITIVE_KEYS
    )
