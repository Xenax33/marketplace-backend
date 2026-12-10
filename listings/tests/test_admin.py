import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from listings.models import Category, ListingImage
from listings.tests.factories import (
    CategoryFactory,
    ListingFactory,
    ListingImageFactory,
)

pytestmark = pytest.mark.django_db

LISTING_CHANGELIST = reverse('admin:listings_listing_changelist')


def count_queries(client, url):
    with CaptureQueriesContext(connection) as context:
        client.get(url)
    return len(context.captured_queries)


def test_listing_changelist_has_no_n_plus_one(admin_client):
    ListingFactory()
    queries_with_one = count_queries(admin_client, LISTING_CHANGELIST)

    ListingFactory.create_batch(5)
    queries_with_six = count_queries(admin_client, LISTING_CHANGELIST)

    assert queries_with_six == queries_with_one


def test_category_admin_rejects_duplicate_slug(admin_client):
    CategoryFactory(slug='gadgets')

    response = admin_client.post(
        reverse('admin:listings_category_add'),
        {'name': 'Gadgets', 'slug': 'gadgets'},
    )

    assert response.status_code == 200
    assert 'already exists' in response.content.decode()
    assert Category.objects.filter(slug='gadgets').count() == 1


def test_category_admin_rejects_slug_of_deleted_category(admin_client):
    CategoryFactory(slug='retired').soft_delete()

    response = admin_client.post(
        reverse('admin:listings_category_add'),
        {'name': 'Retired', 'slug': 'retired'},
    )

    assert 'already exists' in response.content.decode()


def test_admin_delete_soft_deletes_listing_and_images(admin_client):
    image = ListingImageFactory()

    admin_client.post(
        reverse('admin:listings_listing_delete', args=[image.listing_id]),
        {'post': 'yes'},
    )

    image.refresh_from_db()
    assert image.listing.is_deleted
    assert image.is_deleted
    assert ListingImage.objects.filter(pk=image.pk).exists() is False


def test_listing_image_changelist_has_no_n_plus_one(admin_client):
    url = reverse('admin:listings_listingimage_changelist')
    ListingImageFactory()
    queries_with_one = count_queries(admin_client, url)

    ListingImageFactory.create_batch(5)
    queries_with_six = count_queries(admin_client, url)

    assert queries_with_six == queries_with_one
