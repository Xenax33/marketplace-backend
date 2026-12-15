import threading
import time

import pytest
from core.tests.fakes import fake_cloudinary_resource
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection, transaction

from products.models import Product
from products.serializers import ProductImageSerializer
from products.tests.factories import ProductFactory

pytestmark = pytest.mark.django_db(transaction=True)

UPLOAD_SECONDS = 1
MAX_LOCK_WAIT_SECONDS = 0.5


class TestImageUploadLock:
    def test_upload_does_not_hold_the_product_lock(self, monkeypatch):
        product = ProductFactory()
        upload_started = threading.Event()

        def slow_upload(file, **options):
            upload_started.set()
            time.sleep(UPLOAD_SECONDS)
            return fake_cloudinary_resource()

        monkeypatch.setattr('cloudinary.uploader.upload_resource', slow_upload)

        def upload_image():
            try:
                ProductImageSerializer().create(
                    {
                        'product': product,
                        'image': SimpleUploadedFile(
                            'photo.png', b'image-bytes'
                        ),
                    }
                )
            finally:
                connection.close()

        uploader = threading.Thread(target=upload_image)
        uploader.start()
        upload_started.wait(timeout=5)
        started_at = time.monotonic()
        with transaction.atomic():
            Product.objects.select_for_update().get(pk=product.pk)
        waited = time.monotonic() - started_at
        uploader.join()

        assert waited < MAX_LOCK_WAIT_SECONDS
        assert product.images.count() == 1
