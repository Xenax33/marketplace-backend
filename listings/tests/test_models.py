import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from listings.models import Category, Listing, ListingImage
from listings.tests.factories import (
    CategoryFactory,
    ListingFactory,
    ListingImageFactory,
)

pytestmark = pytest.mark.django_db

ACTIVE = Listing.Status.ACTIVE
HIDDEN = Listing.Status.HIDDEN
SOLD_OUT = Listing.Status.SOLD_OUT


class TestStatusSync:
    def test_selling_out_marks_listing_sold_out(self):
        listing = ListingFactory(quantity=1)

        listing.quantity = 0
        listing.save(update_fields=['quantity'])

        listing.refresh_from_db()
        assert listing.status == SOLD_OUT

    def test_restocking_reactivates_listing(self):
        listing = ListingFactory(quantity=0)
        assert listing.status == SOLD_OUT

        listing.quantity = 3
        listing.save(update_fields=['quantity'])

        listing.refresh_from_db()
        assert listing.status == ACTIVE

    def test_hidden_listing_stays_hidden(self):
        listing = ListingFactory(status=HIDDEN, quantity=0)

        listing.quantity = 5
        listing.save(update_fields=['quantity'])

        listing.refresh_from_db()
        assert listing.status == HIDDEN

    def test_unhiding_empty_listing_marks_it_sold_out(self):
        listing = ListingFactory(status=HIDDEN, quantity=0)

        listing.status = ACTIVE
        listing.save(update_fields=['status'])

        listing.refresh_from_db()
        assert listing.status == SOLD_OUT


class TestSoftDeleteCascade:
    def test_deleting_listing_soft_deletes_its_images(self):
        image = ListingImageFactory()

        image.listing.delete()

        assert ListingImage.all_objects.get(pk=image.pk).is_deleted

    def test_bulk_delete_soft_deletes_images(self):
        image = ListingImageFactory()
        other_image = ListingImageFactory()

        Listing.objects.filter(pk=image.listing_id).delete()

        assert ListingImage.all_objects.get(pk=image.pk).is_deleted
        assert not ListingImage.all_objects.get(pk=other_image.pk).is_deleted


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


class TestListingQuantity:
    def test_database_rejects_negative_quantity(self):
        listing = ListingFactory()

        with pytest.raises(IntegrityError), transaction.atomic():
            Listing.objects.filter(pk=listing.pk).update(quantity=-1)

    def test_full_clean_rejects_negative_quantity(self):
        listing = ListingFactory.build(quantity=-1)

        with pytest.raises(ValidationError) as error:
            listing.full_clean(exclude={'seller', 'category'})

        assert set(error.value.message_dict) == {'quantity'}


class TestStr:
    def test_str_methods(self):
        image = ListingImageFactory(position=2)

        assert str(image.listing) == image.listing.title
        assert str(image.listing.category) == image.listing.category.name
        assert str(image) == f'Image 2 of listing {image.listing_id}'
