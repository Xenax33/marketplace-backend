import pytest
from django.urls import reverse

from core.tests.helpers import count_queries
from products.models import Category, ProductImage
from products.tests.factories import (
    CategoryFactory,
    ProductFactory,
    ProductImageFactory,
)

pytestmark = pytest.mark.django_db

PRODUCT_CHANGELIST = reverse('admin:products_product_changelist')
CATEGORY_ADD = reverse('admin:products_category_add')
CATEGORY_CHANGELIST = reverse('admin:products_category_changelist')


class TestProductAdmin:
    def test_search_finds_products_by_seller_email(self, admin_client):
        product = ProductFactory(seller__email='seller@example.com')
        ProductFactory()

        response = admin_client.get(
            PRODUCT_CHANGELIST, {'q': 'seller@example.com'}
        )

        assert list(response.context['cl'].result_list) == [product]

    def test_changelist_has_no_n_plus_one(self, admin_client):
        ProductFactory()
        queries_with_one = count_queries(admin_client, PRODUCT_CHANGELIST)

        ProductFactory.create_batch(5)
        queries_with_six = count_queries(admin_client, PRODUCT_CHANGELIST)

        assert queries_with_six == queries_with_one

    def test_delete_soft_deletes_product_and_images(self, admin_client):
        image = ProductImageFactory()

        admin_client.post(
            reverse('admin:products_product_delete', args=[image.product_id]),
            {'post': 'yes'},
        )

        image.refresh_from_db()
        assert image.product.is_deleted
        assert image.is_deleted
        assert ProductImage.objects.filter(pk=image.pk).exists() is False


class TestCategoryAdmin:
    def change_url(self, category):
        return reverse('admin:products_category_change', args=[category.pk])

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
            self.change_url(category),
            {'name': 'Gadgets & Gizmos', 'slug': 'gadgets'},
        )

        assert response.status_code == 302
        category.refresh_from_db()
        assert category.name == 'Gadgets & Gizmos'

    def test_edit_rejects_slug_of_another_category(self, admin_client):
        CategoryFactory(slug='taken')
        category = CategoryFactory(slug='gadgets')

        response = admin_client.post(
            self.change_url(category),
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


class TestProductImageAdmin:
    def test_changelist_has_no_n_plus_one(self, admin_client):
        url = reverse('admin:products_productimage_changelist')
        ProductImageFactory()
        queries_with_one = count_queries(admin_client, url)

        ProductImageFactory.create_batch(5)
        queries_with_six = count_queries(admin_client, url)

        assert queries_with_six == queries_with_one

    def test_list_shows_soft_deleted_images(self, admin_client):
        image = ProductImageFactory()
        image.soft_delete()

        response = admin_client.get(
            reverse('admin:products_productimage_changelist')
        )

        assert image in response.context['cl'].result_list

    def test_columns_are_real_fields_with_id_as_the_edit_link(
        self, admin_client
    ):
        image = ProductImageFactory()

        response = admin_client.get(
            reverse('admin:products_productimage_changelist')
        )

        changelist = response.context['cl']
        assert changelist.list_display == [
            'action_checkbox',
            'id',
            'product',
            'position',
            'created_at',
            'is_deleted',
        ]
        assert '__str__' not in changelist.list_display
        assert (
            reverse('admin:products_productimage_change', args=[image.pk])
            in response.content.decode()
        )
