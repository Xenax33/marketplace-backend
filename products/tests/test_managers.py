import pytest
from django.core.exceptions import ValidationError

from products.managers import MAX_PRODUCT_IMAGES
from products.models import ProductImage
from products.tests.factories import ProductFactory, ProductImageFactory

pytestmark = pytest.mark.django_db


class TestProductImageAdd:
    def test_first_image_gets_position_zero(self):
        product = ProductFactory()

        image = ProductImage.objects.add(product, 'products/a.png')

        assert image.position == 0
        assert image.product == product

    def test_appends_after_the_highest_position(self):
        product = ProductFactory()
        ProductImageFactory(product=product, position=3)

        image = ProductImage.objects.add(product, 'products/b.png')

        assert image.position == 4

    def test_keeps_an_explicit_position(self):
        product = ProductFactory()

        image = ProductImage.objects.add(product, 'products/c.png', position=2)

        assert image.position == 2

    def test_accepts_the_last_free_slot(self):
        product = ProductFactory()
        ProductImageFactory.create_batch(
            MAX_PRODUCT_IMAGES - 1, product=product
        )

        ProductImage.objects.add(product, 'products/d.png')

        assert product.images.count() == MAX_PRODUCT_IMAGES

    def test_rejects_an_image_over_the_limit(self):
        product = ProductFactory()
        ProductImageFactory.create_batch(MAX_PRODUCT_IMAGES, product=product)

        with pytest.raises(ValidationError, match='at most 5 images') as error:
            ProductImage.objects.add(product, 'products/e.png')

        assert set(error.value.message_dict) == {'image'}
        assert product.images.count() == MAX_PRODUCT_IMAGES

    def test_soft_deleted_images_free_a_slot(self):
        product = ProductFactory()
        images = ProductImageFactory.create_batch(
            MAX_PRODUCT_IMAGES, product=product
        )
        images[0].soft_delete()

        ProductImage.objects.add(product, 'products/f.png')

        assert product.images.count() == MAX_PRODUCT_IMAGES
