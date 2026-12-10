import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from rest_framework.test import APIClient

from core.tests.fakes import fake_cloudinary_resource
from users.tests.factories import UserFactory


@pytest.fixture(autouse=True)
def fake_cloudinary_upload(monkeypatch):
    uploads = []

    def upload_resource(file, **options):
        uploads.append(options)
        return fake_cloudinary_resource()

    monkeypatch.setattr('cloudinary.uploader.upload_resource', upload_resource)
    return uploads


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
