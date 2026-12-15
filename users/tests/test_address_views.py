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

    def test_requires_authentication(self, api_client):
        response = api_client.post(LIST_URL, PAYLOAD)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert not Address.objects.exists()

    def test_requires_mandatory_fields(self, auth_client):
        response = auth_client.post(LIST_URL, {})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {
            'full_name',
            'phone_number',
            'line1',
            'city',
            'country',
        }

    def test_optional_fields_default_to_blank(self, auth_client):
        response = auth_client.post(LIST_URL, PAYLOAD)

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data['line2'] == ''
        assert response.data['state'] == ''
        assert response.data['postal_code'] == ''

    def test_rejects_too_long_full_name(self, auth_client):
        response = auth_client.post(
            LIST_URL, {**PAYLOAD, 'full_name': 'a' * 101}
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {'full_name'}

    @pytest.mark.parametrize(
        ('raw', 'stored'),
        [
            ('+92 300 1234567', '+923001234567'),
            ('+1 (202) 555-0123', '+12025550123'),
            ('+44 20 7946 0958', '+442079460958'),
        ],
    )
    def test_normalizes_phone_number(self, auth_client, raw, stored):
        response = auth_client.post(LIST_URL, {**PAYLOAD, 'phone_number': raw})

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data['phone_number'] == stored

    @pytest.mark.parametrize(
        'raw',
        [
            '+92300abcdefg',
            '+92 300 1234567 ext. 5',
            '+92 300 1234567 #5',
            '++923001234567',
            '03001234567',
            '+92300',
            '<script>',
        ],
    )
    def test_rejects_malformed_phone_number(self, auth_client, raw):
        response = auth_client.post(LIST_URL, {**PAYLOAD, 'phone_number': raw})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {'phone_number'}
        assert not Address.objects.exists()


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

    def test_patch_changes_only_sent_fields(self, auth_client, user):
        address = AddressFactory(
            user=user, city='Lahore', line1='12 Mall Road'
        )

        response = auth_client.patch(detail_url(address), {'city': 'Karachi'})

        assert response.status_code == status.HTTP_200_OK
        address.refresh_from_db()
        assert address.city == 'Karachi'
        assert address.line1 == '12 Mall Road'

    def test_patch_rejects_malformed_phone_number(self, auth_client, user):
        address = AddressFactory(user=user)
        original_phone = str(address.phone_number)

        response = auth_client.patch(
            detail_url(address), {'phone_number': '+1 202 555 0123 ext. 5'}
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        address.refresh_from_db()
        assert str(address.phone_number) == original_phone

    def test_put_is_not_allowed(self, auth_client, user):
        address = AddressFactory(user=user)

        response = auth_client.put(detail_url(address), PAYLOAD)

        assert response.status_code == status.HTTP_405_METHOD_NOT_ALLOWED

    def test_soft_deleted_address_returns_404(self, auth_client, user):
        address = AddressFactory(user=user)
        address.soft_delete()

        response = auth_client.get(detail_url(address))

        assert response.status_code == status.HTTP_404_NOT_FOUND
