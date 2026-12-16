from decimal import Decimal

import pytest
from django.urls import reverse
from rest_framework import status

from products.models import Product
from products.tests.factories import CategoryFactory, ProductFactory
from users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db

PRODUCT_LIST_URL = reverse('product_list')
MY_PRODUCTS_URL = reverse('my_product_list_create')


class ProductBrowseTest:
    def browse(self, api_client, **params):
        return api_client.get(PRODUCT_LIST_URL, params)

    def result_ids(self, response):
        return [product['id'] for product in response.data['results']]


class TestSearch(ProductBrowseTest):
    def test_matches_title_or_description_case_insensitively(self, api_client):
        in_title = ProductFactory(title='Vintage Leica camera')
        in_description = ProductFactory(description='A leica lens included.')
        ProductFactory(title='Mountain bike', description='Barely used.')

        response = self.browse(api_client, search='LEICA')

        assert set(self.result_ids(response)) == {
            in_title.pk,
            in_description.pk,
        }

    def test_every_word_must_match(self, api_client):
        match = ProductFactory(title='iPhone 15 Pro')
        ProductFactory(title='iPhone 12')

        response = self.browse(api_client, search='iphone 15')

        assert self.result_ids(response) == [match.pk]

    def test_no_match_returns_empty_page(self, api_client):
        ProductFactory(title='Mountain bike', description='Barely used.')

        response = self.browse(api_client, search='piano')

        assert response.status_code == status.HTTP_200_OK
        assert response.data['count'] == 0

    def test_blank_search_returns_every_product(self, api_client):
        products = ProductFactory.create_batch(2)

        response = self.browse(api_client, search='   ')

        assert sorted(self.result_ids(response)) == sorted(
            product.pk for product in products
        )

    @pytest.mark.parametrize('term', ['100%', '%', 'cotton_'])
    def test_special_characters_are_matched_literally(self, api_client, term):
        match = ProductFactory(
            title='100% cotton_shirt', description='Soft fabric.'
        )
        ProductFactory(title='Plain shirt', description='Soft fabric.')

        response = self.browse(api_client, search=term)

        assert self.result_ids(response) == [match.pk]

    def test_never_returns_hidden_or_sold_out_products(self, api_client):
        ProductFactory(title='Leica camera', status=Product.Status.HIDDEN)
        ProductFactory(title='Leica lens', quantity=0)

        response = self.browse(api_client, search='leica')

        assert self.result_ids(response) == []


class TestFilters(ProductBrowseTest):
    def test_by_category_slug(self, api_client):
        category = CategoryFactory(slug='cameras')
        match = ProductFactory(category=category)
        ProductFactory()

        response = self.browse(api_client, category='cameras')

        assert self.result_ids(response) == [match.pk]

    def test_unknown_category_returns_empty_page(self, api_client):
        ProductFactory()

        response = self.browse(api_client, category='no-such-category')

        assert response.status_code == status.HTTP_200_OK
        assert self.result_ids(response) == []

    def test_by_price_range_inclusive(self, api_client):
        cheap = ProductFactory(price=Decimal('100.00'))
        mid = ProductFactory(price=Decimal('500.00'))
        ProductFactory(price=Decimal('900.01'))

        response = self.browse(api_client, min_price='100', max_price='900')

        assert set(self.result_ids(response)) == {cheap.pk, mid.pk}

    def test_by_min_price_only(self, api_client):
        ProductFactory(price=Decimal('99.99'))
        at_min = ProductFactory(price=Decimal('100.00'))
        above = ProductFactory(price=Decimal('5000.00'))

        response = self.browse(api_client, min_price='100')

        assert set(self.result_ids(response)) == {at_min.pk, above.pk}

    def test_by_max_price_only_including_boundary(self, api_client):
        below = ProductFactory(price=Decimal('10.00'))
        at_max = ProductFactory(price=Decimal('900.00'))
        ProductFactory(price=Decimal('900.01'))

        response = self.browse(api_client, max_price='900')

        assert set(self.result_ids(response)) == {below.pk, at_max.pk}

    def test_by_city_case_insensitively(self, api_client):
        match = ProductFactory(city='Lahore')
        ProductFactory(city='Karachi')

        response = self.browse(api_client, city='lahore')

        assert self.result_ids(response) == [match.pk]

    def test_by_condition(self, api_client):
        new = ProductFactory(condition=Product.Condition.NEW)
        ProductFactory(condition=Product.Condition.USED)

        response = self.browse(api_client, condition='new')

        assert self.result_ids(response) == [new.pk]

    def test_by_seller_username(self, api_client):
        seller = UserFactory(username='saad')
        match = ProductFactory(seller=seller)
        ProductFactory()

        response = self.browse(api_client, seller='Saad')

        assert self.result_ids(response) == [match.pk]

    def test_filters_combine(self, api_client):
        category = CategoryFactory(slug='bikes')
        match = ProductFactory(category=category, city='Lahore')
        ProductFactory(category=category, city='Karachi')
        ProductFactory(city='Lahore')

        response = self.browse(api_client, category='bikes', city='lahore')

        assert self.result_ids(response) == [match.pk]

    @pytest.mark.parametrize(
        ('param', 'value'),
        [
            ('condition', 'broken'),
            ('min_price', 'cheap'),
            ('max_price', 'expensive'),
        ],
    )
    def test_invalid_values_return_400(self, api_client, param, value):
        response = self.browse(api_client, **{param: value})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert param in response.data

    def test_filtering_keeps_query_count(
        self, api_client, django_assert_num_queries
    ):
        ProductFactory.create_batch(3, city='Lahore', title='Road bike')

        with django_assert_num_queries(3):
            self.browse(
                api_client, city='lahore', search='bike', ordering='price'
            )

    def test_min_price_above_max_price_returns_empty_page(self, api_client):
        ProductFactory(price=Decimal('50.00'))

        response = self.browse(api_client, min_price='100', max_price='10')

        assert response.status_code == status.HTTP_200_OK
        assert self.result_ids(response) == []

    def test_unknown_city_returns_empty_page(self, api_client):
        ProductFactory(city='Lahore')

        response = self.browse(api_client, city='Atlantis')

        assert response.status_code == status.HTTP_200_OK
        assert self.result_ids(response) == []

    def test_products_in_deleted_category_are_hidden(self, api_client):
        product = ProductFactory()
        product.category.soft_delete()

        browse_response = self.browse(api_client)
        detail_response = api_client.get(
            reverse('product_detail', args=[product.pk])
        )

        assert self.result_ids(browse_response) == []
        assert detail_response.status_code == status.HTTP_404_NOT_FOUND


class TestOrdering(ProductBrowseTest):
    def test_defaults_to_newest_first(self, api_client):
        older = ProductFactory()
        newer = ProductFactory()

        response = self.browse(api_client)

        assert self.result_ids(response) == [newer.pk, older.pk]

    def test_by_price_ascending_and_descending(self, api_client):
        expensive = ProductFactory(price=Decimal('900.00'))
        cheap = ProductFactory(price=Decimal('100.00'))

        ascending = self.browse(api_client, ordering='price')
        descending = self.browse(api_client, ordering='-price')

        assert self.result_ids(ascending) == [cheap.pk, expensive.pk]
        assert self.result_ids(descending) == [expensive.pk, cheap.pk]

    def test_by_created_at_oldest_first(self, api_client):
        older = ProductFactory()
        newer = ProductFactory()

        response = self.browse(api_client, ordering='created_at')

        assert self.result_ids(response) == [older.pk, newer.pk]

    def test_equal_prices_are_ordered_by_newest_id(self, api_client):
        first = ProductFactory(price=Decimal('50.00'))
        second = ProductFactory(price=Decimal('50.00'))

        response = self.browse(api_client, ordering='price')

        assert self.result_ids(response) == [second.pk, first.pk]

    def test_ignores_unknown_ordering_fields(self, api_client):
        ProductFactory()

        response = self.browse(api_client, ordering='seller__password')

        assert response.status_code == status.HTTP_200_OK


class TestMyProductFilters(ProductBrowseTest):
    def test_by_status(self, auth_client, user):
        hidden = ProductFactory(seller=user, status=Product.Status.HIDDEN)
        ProductFactory(seller=user)

        response = auth_client.get(MY_PRODUCTS_URL, {'status': 'hidden'})

        assert self.result_ids(response) == [hidden.pk]

    def test_by_title_search(self, auth_client, user):
        match = ProductFactory(seller=user, title='Oak dining table')
        ProductFactory(seller=user, title='Office chair')

        response = auth_client.get(MY_PRODUCTS_URL, {'search': 'oak'})

        assert self.result_ids(response) == [match.pk]

    def test_search_never_returns_other_sellers_products(
        self, auth_client, user
    ):
        own = ProductFactory(seller=user, title='Oak dining table')
        ProductFactory(title='Oak bookshelf')

        response = auth_client.get(MY_PRODUCTS_URL, {'search': 'oak'})

        assert self.result_ids(response) == [own.pk]

    def test_status_and_search_combine(self, auth_client, user):
        match = ProductFactory(
            seller=user, title='Oak desk', status=Product.Status.HIDDEN
        )
        ProductFactory(seller=user, title='Oak table')
        ProductFactory(
            seller=user, title='Pine desk', status=Product.Status.HIDDEN
        )

        response = auth_client.get(
            MY_PRODUCTS_URL, {'status': 'hidden', 'search': 'oak'}
        )

        assert self.result_ids(response) == [match.pk]

    def test_invalid_status_returns_400(self, auth_client):
        response = auth_client.get(MY_PRODUCTS_URL, {'status': 'archived'})

        assert response.status_code == status.HTTP_400_BAD_REQUEST


class TestPagination(ProductBrowseTest):
    def test_splits_results_into_pages_of_twenty(self, api_client):
        ProductFactory.create_batch(21)

        first_page = self.browse(api_client)
        second_page = self.browse(api_client, page=2)

        assert first_page.data['count'] == 21
        assert len(first_page.data['results']) == 20
        assert first_page.data['next'] is not None
        assert len(second_page.data['results']) == 1
        assert second_page.data['next'] is None

    @pytest.mark.parametrize('page', ['2', '0', 'last-but-one'])
    def test_invalid_page_returns_404(self, api_client, page):
        ProductFactory()

        response = self.browse(api_client, page=page)

        assert response.status_code == status.HTTP_404_NOT_FOUND
