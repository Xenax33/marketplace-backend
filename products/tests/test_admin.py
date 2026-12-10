import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from products.models import Category, ProductImage
from products.tests.factories import (
    CategoryFactory,
    ProductFactory,
    ProductImageFactory,
)

pytestmark = pytest.mark.django_db

PRODUCT_CHANGELIST = reverse('admin:products_product_changelist')


def count_queries(client, url):
    with CaptureQueriesContext(connection) as context:
        client.get(url)
    return len(context.captured_queries)


def test_product_changelist_has_no_n_plus_one(admin_client):
    ProductFactory()
    queries_with_one = count_queries(admin_client, PRODUCT_CHANGELIST)

    ProductFactory.create_batch(5)
    queries_with_six = count_queries(admin_client, PRODUCT_CHANGELIST)

    assert queries_with_six == queries_with_one


def test_category_admin_rejects_duplicate_slug(admin_client):
    CategoryFactory(slug='gadgets')

    response = admin_client.post(
        reverse('admin:products_category_add'),
        {'name': 'Gadgets', 'slug': 'gadgets'},
    )

    assert response.status_code == 200
    assert 'already exists' in response.content.decode()
    assert Category.objects.filter(slug='gadgets').count() == 1


def test_category_admin_rejects_slug_of_deleted_category(admin_client):
    CategoryFactory(slug='retired').soft_delete()

    response = admin_client.post(
        reverse('admin:products_category_add'),
        {'name': 'Retired', 'slug': 'retired'},
    )

    assert 'already exists' in response.content.decode()


def test_admin_delete_soft_deletes_product_and_images(admin_client):
    image = ProductImageFactory()

    admin_client.post(
        reverse('admin:products_product_delete', args=[image.product_id]),
        {'post': 'yes'},
    )

    image.refresh_from_db()
    assert image.product.is_deleted
    assert image.is_deleted
    assert ProductImage.objects.filter(pk=image.pk).exists() is False
