from decimal import Decimal

import pytest
from django.urls import reverse
from rest_framework import status

from listings.models import Listing
from listings.tests.factories import CategoryFactory, ListingFactory
from users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db

LISTING_LIST_URL = reverse('listing_list')
MY_LISTINGS_URL = reverse('my_listing_list_create')


def browse(api_client, **params):
    return api_client.get(LISTING_LIST_URL, params)


def result_ids(response):
    return [listing['id'] for listing in response.data['results']]


class TestSearch:
    def test_matches_title_or_description_case_insensitively(self, api_client):
        in_title = ListingFactory(title='Vintage Leica camera')
        in_description = ListingFactory(description='A leica lens included.')
        ListingFactory(title='Mountain bike', description='Barely used.')

        response = browse(api_client, search='LEICA')

        assert set(result_ids(response)) == {in_title.pk, in_description.pk}

    def test_every_word_must_match(self, api_client):
        match = ListingFactory(title='iPhone 15 Pro')
        ListingFactory(title='iPhone 12')

        response = browse(api_client, search='iphone 15')

        assert result_ids(response) == [match.pk]

    def test_no_match_returns_empty_page(self, api_client):
        ListingFactory(title='Mountain bike', description='Barely used.')

        response = browse(api_client, search='piano')

        assert response.status_code == status.HTTP_200_OK
        assert response.data['count'] == 0

    def test_never_returns_hidden_or_sold_out_listings(self, api_client):
        ListingFactory(title='Leica camera', status=Listing.Status.HIDDEN)
        ListingFactory(title='Leica lens', quantity=0)

        response = browse(api_client, search='leica')

        assert result_ids(response) == []


class TestFilters:
    def test_by_category_slug(self, api_client):
        category = CategoryFactory(slug='cameras')
        match = ListingFactory(category=category)
        ListingFactory()

        response = browse(api_client, category='cameras')

        assert result_ids(response) == [match.pk]

    def test_unknown_category_returns_empty_page(self, api_client):
        ListingFactory()

        response = browse(api_client, category='no-such-category')

        assert response.status_code == status.HTTP_200_OK
        assert result_ids(response) == []

    def test_by_price_range_inclusive(self, api_client):
        cheap = ListingFactory(price=Decimal('100.00'))
        mid = ListingFactory(price=Decimal('500.00'))
        ListingFactory(price=Decimal('900.01'))

        response = browse(api_client, min_price='100', max_price='900')

        assert set(result_ids(response)) == {cheap.pk, mid.pk}

    def test_by_min_price_only(self, api_client):
        ListingFactory(price=Decimal('99.99'))
        at_min = ListingFactory(price=Decimal('100.00'))
        above = ListingFactory(price=Decimal('5000.00'))

        response = browse(api_client, min_price='100')

        assert set(result_ids(response)) == {at_min.pk, above.pk}

    def test_by_max_price_only_including_boundary(self, api_client):
        below = ListingFactory(price=Decimal('10.00'))
        at_max = ListingFactory(price=Decimal('900.00'))
        ListingFactory(price=Decimal('900.01'))

        response = browse(api_client, max_price='900')

        assert set(result_ids(response)) == {below.pk, at_max.pk}

    def test_by_city_case_insensitively(self, api_client):
        match = ListingFactory(city='Lahore')
        ListingFactory(city='Karachi')

        response = browse(api_client, city='lahore')

        assert result_ids(response) == [match.pk]

    def test_by_condition(self, api_client):
        new = ListingFactory(condition=Listing.Condition.NEW)
        ListingFactory(condition=Listing.Condition.USED)

        response = browse(api_client, condition='new')

        assert result_ids(response) == [new.pk]

    def test_by_seller_username(self, api_client):
        seller = UserFactory(username='saad')
        match = ListingFactory(seller=seller)
        ListingFactory()

        response = browse(api_client, seller='Saad')

        assert result_ids(response) == [match.pk]

    def test_filters_combine(self, api_client):
        category = CategoryFactory(slug='bikes')
        match = ListingFactory(category=category, city='Lahore')
        ListingFactory(category=category, city='Karachi')
        ListingFactory(city='Lahore')

        response = browse(api_client, category='bikes', city='lahore')

        assert result_ids(response) == [match.pk]

    @pytest.mark.parametrize(
        ('param', 'value'),
        [
            ('condition', 'broken'),
            ('min_price', 'cheap'),
            ('max_price', 'expensive'),
        ],
    )
    def test_invalid_values_return_400(self, api_client, param, value):
        response = browse(api_client, **{param: value})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert param in response.data

    def test_filtering_keeps_query_count(
        self, api_client, django_assert_num_queries
    ):
        ListingFactory.create_batch(3, city='Lahore', title='Road bike')

        with django_assert_num_queries(3):
            browse(api_client, city='lahore', search='bike', ordering='price')


class TestOrdering:
    def test_defaults_to_newest_first(self, api_client):
        older = ListingFactory()
        newer = ListingFactory()

        response = browse(api_client)

        assert result_ids(response) == [newer.pk, older.pk]

    def test_by_price_ascending_and_descending(self, api_client):
        expensive = ListingFactory(price=Decimal('900.00'))
        cheap = ListingFactory(price=Decimal('100.00'))

        ascending = browse(api_client, ordering='price')
        descending = browse(api_client, ordering='-price')

        assert result_ids(ascending) == [cheap.pk, expensive.pk]
        assert result_ids(descending) == [expensive.pk, cheap.pk]

    def test_by_created_at_oldest_first(self, api_client):
        older = ListingFactory()
        newer = ListingFactory()

        response = browse(api_client, ordering='created_at')

        assert result_ids(response) == [older.pk, newer.pk]

    def test_equal_prices_are_ordered_by_newest_id(self, api_client):
        first = ListingFactory(price=Decimal('50.00'))
        second = ListingFactory(price=Decimal('50.00'))

        response = browse(api_client, ordering='price')

        assert result_ids(response) == [second.pk, first.pk]

    def test_ignores_unknown_ordering_fields(self, api_client):
        ListingFactory()

        response = browse(api_client, ordering='seller__password')

        assert response.status_code == status.HTTP_200_OK


class TestMyListingFilters:
    def test_by_status(self, auth_client, user):
        hidden = ListingFactory(seller=user, status=Listing.Status.HIDDEN)
        ListingFactory(seller=user)

        response = auth_client.get(MY_LISTINGS_URL, {'status': 'hidden'})

        assert result_ids(response) == [hidden.pk]

    def test_by_title_search(self, auth_client, user):
        match = ListingFactory(seller=user, title='Oak dining table')
        ListingFactory(seller=user, title='Office chair')

        response = auth_client.get(MY_LISTINGS_URL, {'search': 'oak'})

        assert result_ids(response) == [match.pk]

    def test_search_never_returns_other_sellers_listings(
        self, auth_client, user
    ):
        own = ListingFactory(seller=user, title='Oak dining table')
        ListingFactory(title='Oak bookshelf')

        response = auth_client.get(MY_LISTINGS_URL, {'search': 'oak'})

        assert result_ids(response) == [own.pk]

    def test_status_and_search_combine(self, auth_client, user):
        match = ListingFactory(
            seller=user, title='Oak desk', status=Listing.Status.HIDDEN
        )
        ListingFactory(seller=user, title='Oak table')
        ListingFactory(
            seller=user, title='Pine desk', status=Listing.Status.HIDDEN
        )

        response = auth_client.get(
            MY_LISTINGS_URL, {'status': 'hidden', 'search': 'oak'}
        )

        assert result_ids(response) == [match.pk]

    def test_invalid_status_returns_400(self, auth_client):
        response = auth_client.get(MY_LISTINGS_URL, {'status': 'archived'})

        assert response.status_code == status.HTTP_400_BAD_REQUEST


def test_listings_in_deleted_category_are_hidden(api_client):
    listing = ListingFactory()
    listing.category.soft_delete()

    browse_response = browse(api_client)
    detail_response = api_client.get(
        reverse('listing_detail', args=[listing.pk])
    )

    assert result_ids(browse_response) == []
    assert detail_response.status_code == status.HTTP_404_NOT_FOUND
