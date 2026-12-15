import pytest
from django.core.exceptions import ValidationError
from django.core.files.storage import default_storage
from django.db import IntegrityError, transaction

from products.models import Category, Product, ProductImage
from products.tests.factories import (
    CategoryFactory,
    ProductFactory,
    ProductImageFactory,
)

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


class TestCategorySeed:
    def test_initial_categories_are_seeded(self):
        assert Category.objects.filter(slug='electronics').exists()
        assert Category.objects.filter(slug='mobile-phones').exists()


class TestCategoryValidateUnique:
    def test_rejects_slug_of_live_category(self):
        CategoryFactory(slug='gadgets')

        with pytest.raises(ValidationError, match='already exists') as error:
            Category(name='Gadgets', slug='gadgets').validate_unique()

        assert set(error.value.message_dict) == {'slug'}

    def test_rejects_slug_of_deleted_category(self):
        CategoryFactory(slug='retired').soft_delete()

        with pytest.raises(ValidationError, match='already exists'):
            Category(name='Retired', slug='retired').validate_unique()

    def test_accepts_unused_slug(self):
        CategoryFactory(slug='gadgets')

        Category(name='Gizmos', slug='gizmos').validate_unique()

    def test_accepts_own_slug(self):
        category = CategoryFactory(slug='gadgets')

        category.validate_unique()

    def test_skips_excluded_slug(self):
        CategoryFactory(slug='gadgets')

        Category(name='Gadgets', slug='gadgets').validate_unique(
            exclude={'slug'}
        )


class TestProductQuantity:
    def test_database_rejects_negative_quantity(self):
        product = ProductFactory()

        with pytest.raises(IntegrityError), transaction.atomic():
            Product.objects.filter(pk=product.pk).update(quantity=-1)

    def test_full_clean_rejects_negative_quantity(self):
        product = ProductFactory.build(quantity=-1)

        with pytest.raises(ValidationError) as error:
            product.full_clean(exclude={'seller', 'category'})

        assert set(error.value.message_dict) == {'quantity'}


class TestAddStock:
    def test_increases_quantity(self):
        product = ProductFactory(quantity=2)

        product.add_stock(3)

        product.refresh_from_db()
        assert product.quantity == 5

    def test_restocking_a_sold_out_product_reactivates_it(self):
        product = ProductFactory(quantity=0, status=Product.Status.SOLD_OUT)

        product.add_stock(1)

        product.refresh_from_db()
        assert product.status == ACTIVE

    def test_hidden_product_stays_hidden(self):
        product = ProductFactory(quantity=0, status=HIDDEN)

        product.add_stock(2)

        product.refresh_from_db()
        assert product.status == HIDDEN


class TestRemoveStock:
    def test_reduces_quantity(self):
        product = ProductFactory(quantity=5)

        product.remove_stock(2)

        product.refresh_from_db()
        assert product.quantity == 3
        assert product.status == ACTIVE

    def test_last_unit_marks_product_sold_out(self):
        product = ProductFactory(quantity=2)

        product.remove_stock(2)

        product.refresh_from_db()
        assert product.quantity == 0
        assert product.status == Product.Status.SOLD_OUT

    def test_cannot_go_below_zero(self):
        product = ProductFactory(quantity=1)

        with pytest.raises(IntegrityError, match='quantity'):
            with transaction.atomic():
                product.remove_stock(2)


class TestStr:
    def test_str_methods(self):
        image = ProductImageFactory(position=2)

        assert str(image.product) == image.product.title
        assert str(image.product.category) == image.product.category.name
        assert str(image) == f'Image 2 of product {image.product_id}'


class TestProductImageFile:
    def test_is_stored_under_products(self):
        image = ProductImageFactory()

        assert image.image.name.startswith('products/')
        assert default_storage.exists(image.image.name)

    def test_url_points_to_media(self):
        image = ProductImageFactory()

        assert image.image.url == f'/media/{image.image.name}'


class TestOrderedImagesPrefetch:
    def test_images_come_back_by_position_without_deleted_ones(self):
        product = ProductFactory()
        second = ProductImageFactory(product=product, position=2)
        first = ProductImageFactory(product=product, position=0)
        ProductImageFactory(product=product, position=1).delete()

        loaded = Product.objects.prefetch_related(
            ProductImage.objects.ordered_prefetch('images')
        ).get(pk=product.pk)

        assert loaded.ordered_images == [first, second]

    def test_works_through_a_relation(self):
        image = ProductImageFactory()

        loaded = ProductImage.objects.prefetch_related(
            ProductImage.objects.ordered_prefetch('product__images')
        ).get(pk=image.pk)

        assert loaded.product.ordered_images == [image]
