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
CATEGORY_ADD = reverse('admin:listings_category_add')
CATEGORY_CHANGELIST = reverse('admin:listings_category_changelist')


def count_queries(client, url):
    with CaptureQueriesContext(connection) as context:
        client.get(url)
    return len(context.captured_queries)


def category_change_url(category):
    return reverse('admin:listings_category_change', args=[category.pk])


class TestListingAdmin:
    def test_changelist_has_no_n_plus_one(self, admin_client):
        ListingFactory()
        queries_with_one = count_queries(admin_client, LISTING_CHANGELIST)

        ListingFactory.create_batch(5)
        queries_with_six = count_queries(admin_client, LISTING_CHANGELIST)

        assert queries_with_six == queries_with_one

    def test_delete_soft_deletes_listing_and_images(self, admin_client):
        image = ListingImageFactory()

        admin_client.post(
            reverse('admin:listings_listing_delete', args=[image.listing_id]),
            {'post': 'yes'},
        )

        image.refresh_from_db()
        assert image.listing.is_deleted
        assert image.is_deleted
        assert ListingImage.objects.filter(pk=image.pk).exists() is False


class TestCategoryAdmin:
    def test_creates_category(self, admin_client):
        response = admin_client.post(
            CATEGORY_ADD, {'name': 'Gadgets', 'slug': 'gadgets'}
        )

        assert response.status_code == 302
        assert Category.objects.filter(slug='gadgets').exists()

    def test_rejects_duplicate_slug(self, admin_client):
        CategoryFactory(slug='gadgets')

        response = admin_client.post(
            CATEGORY_ADD, {'name': 'Gadgets', 'slug': 'gadgets'}
        )

        assert response.status_code == 200
        assert 'already exists' in response.content.decode()
        assert Category.objects.filter(slug='gadgets').count() == 1

    def test_rejects_slug_of_deleted_category(self, admin_client):
        CategoryFactory(slug='retired').soft_delete()

        response = admin_client.post(
            CATEGORY_ADD, {'name': 'Retired', 'slug': 'retired'}
        )

        assert response.status_code == 200
        assert 'already exists' in response.content.decode()

    @pytest.mark.parametrize('slug', ['two words', 'café!', ''])
    def test_rejects_invalid_slug(self, admin_client, slug):
        response = admin_client.post(
            CATEGORY_ADD, {'name': 'Gadgets', 'slug': slug}
        )

        assert response.status_code == 200
        assert set(response.context['adminform'].form.errors) == {'slug'}
        assert not Category.objects.filter(name='Gadgets').exists()

    def test_edit_keeps_own_slug(self, admin_client):
        category = CategoryFactory(name='Gadgets', slug='gadgets')

        response = admin_client.post(
            category_change_url(category),
            {'name': 'Gadgets & Gizmos', 'slug': 'gadgets'},
        )

        assert response.status_code == 302
        category.refresh_from_db()
        assert category.name == 'Gadgets & Gizmos'

    def test_edit_rejects_slug_of_another_category(self, admin_client):
        CategoryFactory(slug='taken')
        category = CategoryFactory(slug='gadgets')

        response = admin_client.post(
            category_change_url(category),
            {'name': category.name, 'slug': 'taken'},
        )

        assert response.status_code == 200
        category.refresh_from_db()
        assert category.slug == 'gadgets'

    @pytest.mark.parametrize(
        ('is_null', 'shown', 'hidden'),
        [('True', 'live', 'retired'), ('False', 'retired', 'live')],
    )
    def test_deleted_at_filter_separates_live_and_deleted_categories(
        self, admin_client, is_null, shown, hidden
    ):
        CategoryFactory(slug='live')
        CategoryFactory(slug='retired').soft_delete()

        response = admin_client.get(
            CATEGORY_CHANGELIST, {'deleted_at__isnull': is_null}
        )

        slugs = [
            category.slug for category in response.context['cl'].result_list
        ]
        assert shown in slugs
        assert hidden not in slugs
