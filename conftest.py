import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from rest_framework.test import APIClient

from users.tests.factories import UserFactory


@pytest.fixture
def make_image():
    def build(image_format='PNG', name='image.png'):
        buffer = io.BytesIO()
        Image.new('RGB', (10, 10)).save(buffer, format=image_format)
        return SimpleUploadedFile(name, buffer.getvalue())

    return build


@pytest.fixture
def user(db):
    return UserFactory()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def admin_client(client, db):
    client.force_login(UserFactory(is_staff=True, is_superuser=True))
    return client


@pytest.fixture
def auth_client(api_client, user):
    api_client.force_authenticate(user=user)
    return api_client
