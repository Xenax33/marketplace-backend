import pytest

from products.models import Category, Product, ProductImage
from products.tests.factories import ProductFactory, ProductImageFactory

pytestmark = pytest.mark.django_db

ACTIVE = Product.Status.ACTIVE
HIDDEN = Product.Status.HIDDEN
SOLD_OUT = Product.Status.SOLD_OUT


class TestStatusSync:
    def test_selling_out_marks_product_sold_out(self):
        product = ProductFactory(quantity=1)

        product.quantity = 0
        product.save(update_fields=['quantity'])

        product.refresh_from_db()
        assert product.status == SOLD_OUT

    def test_restocking_reactivates_product(self):
        product = ProductFactory(quantity=0)
        assert product.status == SOLD_OUT

        product.quantity = 3
        product.save(update_fields=['quantity'])

        product.refresh_from_db()
        assert product.status == ACTIVE

    def test_hidden_product_stays_hidden(self):
        product = ProductFactory(status=HIDDEN, quantity=0)

        product.quantity = 5
        product.save(update_fields=['quantity'])

        product.refresh_from_db()
        assert product.status == HIDDEN

    def test_unhiding_empty_product_marks_it_sold_out(self):
        product = ProductFactory(status=HIDDEN, quantity=0)

        product.status = ACTIVE
        product.save(update_fields=['status'])

        product.refresh_from_db()
        assert product.status == SOLD_OUT


class TestSoftDeleteCascade:
    def test_deleting_product_soft_deletes_its_images(self):
        image = ProductImageFactory()

        image.product.delete()

        assert ProductImage.all_objects.get(pk=image.pk).is_deleted

    def test_bulk_delete_soft_deletes_images(self):
        image = ProductImageFactory()
        other_image = ProductImageFactory()

        Product.objects.filter(pk=image.product_id).delete()

        assert ProductImage.all_objects.get(pk=image.pk).is_deleted
        assert not ProductImage.all_objects.get(pk=other_image.pk).is_deleted


def test_initial_categories_are_seeded():
    assert Category.objects.filter(slug='electronics').exists()
    assert Category.objects.filter(slug='mobile-phones').exists()


def test_str_methods():
    image = ProductImageFactory(position=2)

    assert str(image.product) == image.product.title
    assert str(image.product.category) == image.product.category.name
    assert str(image) == f'Image 2 of product {image.product_id}'
