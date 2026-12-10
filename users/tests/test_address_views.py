import pytest
from django.urls import reverse
from rest_framework import status

from users.models import Address
from users.tests.factories import AddressFactory

pytestmark = pytest.mark.django_db

LIST_URL = reverse('address_list_create')
PAYLOAD = {
    'full_name': 'Saad Akbar',
    'phone_number': '+923001234567',
    'line1': '12 Mall Road',
    'city': 'Lahore',
    'country': 'PK',
}


def detail_url(address):
    return reverse('address_detail', args=[address.pk])


class TestAddressList:
    def test_lists_only_own_addresses_default_first(self, auth_client, user):
        older_default = AddressFactory(user=user, is_default=True)
        newer = AddressFactory(user=user)
        AddressFactory()

        response = auth_client.get(LIST_URL)

        assert response.status_code == status.HTTP_200_OK
        ids = [address['id'] for address in response.data['results']]
        assert ids == [older_default.pk, newer.pk]

    def test_query_count_does_not_grow_with_addresses(
        self, auth_client, user, django_assert_num_queries
    ):
        AddressFactory.create_batch(5, user=user)

        with django_assert_num_queries(2):
            auth_client.get(LIST_URL)

    def test_requires_authentication(self, api_client):
        response = api_client.get(LIST_URL)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED


class TestAddressCreate:
    def test_first_address_becomes_default(self, auth_client, user):
        response = auth_client.post(LIST_URL, PAYLOAD)

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data['is_default'] is True
        assert response.data['country'] == 'PK'
        assert Address.objects.get().user == user

    def test_second_address_is_not_default(self, auth_client, user):
        AddressFactory(user=user, is_default=True)

        response = auth_client.post(LIST_URL, PAYLOAD)

        assert response.data['is_default'] is False

    def test_new_default_unsets_previous_default(self, auth_client, user):
        previous = AddressFactory(user=user, is_default=True)

        auth_client.post(LIST_URL, {**PAYLOAD, 'is_default': True})

        previous.refresh_from_db()
        assert previous.is_default is False

    def test_rejects_invalid_country(self, auth_client):
        response = auth_client.post(LIST_URL, {**PAYLOAD, 'country': 'XX'})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'country' in response.data


class TestAddressDetail:
    def test_other_users_address_returns_404(self, auth_client):
        other = AddressFactory()

        responses = [
            auth_client.get(detail_url(other)),
            auth_client.patch(detail_url(other), {'city': 'Karachi'}),
            auth_client.delete(detail_url(other)),
        ]

        assert all(
            response.status_code == status.HTTP_404_NOT_FOUND
            for response in responses
        )
        other.refresh_from_db()
        assert other.city != 'Karachi'
        assert not other.is_deleted

    def test_marking_default_moves_default(self, auth_client, user):
        previous = AddressFactory(user=user, is_default=True)
        address = AddressFactory(user=user)

        response = auth_client.patch(detail_url(address), {'is_default': True})

        assert response.status_code == status.HTTP_200_OK
        previous.refresh_from_db()
        address.refresh_from_db()
        assert previous.is_default is False
        assert address.is_default is True

    def test_delete_soft_deletes(self, auth_client, user):
        address = AddressFactory(user=user)

        response = auth_client.delete(detail_url(address))

        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert Address.all_objects.get(pk=address.pk).is_deleted
        assert not Address.objects.filter(pk=address.pk).exists()
