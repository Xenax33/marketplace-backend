import pytest
from django.urls import reverse
from rest_framework import status

from users.models import Address
from users.tests.factories import AddressFactory

pytestmark = pytest.mark.django_db

ADDRESS_URL = reverse('me_address')
PAYLOAD = {
    'full_name': 'Saad Akbar',
    'phone_number': '+923001234567',
    'line1': '12 Mall Road',
    'city': 'Lahore',
    'country': 'PK',
}
ADDRESS_FIELDS = {
    'full_name',
    'phone_number',
    'line1',
    'line2',
    'city',
    'state',
    'postal_code',
    'country',
}


class TestAddressRetrieve:
    def test_returns_own_address(self, auth_client, user):
        address = AddressFactory(user=user, city='Lahore')
        AddressFactory(city='Karachi')

        response = auth_client.get(ADDRESS_URL)

        assert response.status_code == status.HTTP_200_OK
        assert set(response.data) == ADDRESS_FIELDS
        assert response.data['city'] == address.city

    def test_returns_404_without_an_address(self, auth_client):
        response = auth_client.get(ADDRESS_URL)

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_returns_404_after_soft_delete(self, auth_client, user):
        AddressFactory(user=user).soft_delete()

        response = auth_client.get(ADDRESS_URL)

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_uses_one_query(
        self, auth_client, user, django_assert_num_queries
    ):
        AddressFactory(user=user)

        with django_assert_num_queries(1):
            auth_client.get(ADDRESS_URL)

    def test_requires_authentication(self, api_client):
        response = api_client.get(ADDRESS_URL)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED


class TestAddressCreate:
    def test_creates_address_for_current_user(self, auth_client, user):
        response = auth_client.post(ADDRESS_URL, PAYLOAD)

        assert response.status_code == status.HTTP_201_CREATED
        assert set(response.data) == ADDRESS_FIELDS
        assert response.data['country'] == 'PK'
        assert Address.objects.get().user == user

    def test_rejects_a_second_address(self, auth_client, user):
        existing = AddressFactory(user=user)

        response = auth_client.post(ADDRESS_URL, PAYLOAD)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.data == {
            'non_field_errors': ['You already have an address.']
        }
        assert list(Address.objects.all()) == [existing]

    def test_allows_a_new_address_after_deleting_the_old_one(
        self, auth_client, user
    ):
        AddressFactory(user=user).soft_delete()

        response = auth_client.post(ADDRESS_URL, PAYLOAD)

        assert response.status_code == status.HTTP_201_CREATED
        assert Address.objects.filter(user=user).count() == 1

    def test_other_users_address_does_not_block(self, auth_client):
        AddressFactory()

        response = auth_client.post(ADDRESS_URL, PAYLOAD)

        assert response.status_code == status.HTTP_201_CREATED

    def test_rejects_invalid_country(self, auth_client):
        response = auth_client.post(ADDRESS_URL, {**PAYLOAD, 'country': 'XX'})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'country' in response.data

    def test_requires_authentication(self, api_client):
        response = api_client.post(ADDRESS_URL, PAYLOAD)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert not Address.objects.exists()

    def test_requires_mandatory_fields(self, auth_client):
        response = auth_client.post(ADDRESS_URL, {})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {
            'full_name',
            'phone_number',
            'line1',
            'city',
            'country',
        }

    def test_optional_fields_default_to_blank(self, auth_client):
        response = auth_client.post(ADDRESS_URL, PAYLOAD)

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data['line2'] == ''
        assert response.data['state'] == ''
        assert response.data['postal_code'] == ''

    def test_rejects_too_long_full_name(self, auth_client):
        response = auth_client.post(
            ADDRESS_URL, {**PAYLOAD, 'full_name': 'a' * 101}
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
        response = auth_client.post(
            ADDRESS_URL, {**PAYLOAD, 'phone_number': raw}
        )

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
        response = auth_client.post(
            ADDRESS_URL, {**PAYLOAD, 'phone_number': raw}
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {'phone_number'}
        assert not Address.objects.exists()


class TestAddressUpdate:
    def test_patch_changes_only_sent_fields(self, auth_client, user):
        address = AddressFactory(
            user=user, city='Lahore', line1='12 Mall Road'
        )

        response = auth_client.patch(ADDRESS_URL, {'city': 'Karachi'})

        assert response.status_code == status.HTTP_200_OK
        address.refresh_from_db()
        assert address.city == 'Karachi'
        assert address.line1 == '12 Mall Road'

    def test_patch_never_touches_other_users_address(self, auth_client, user):
        AddressFactory(user=user, city='Lahore')
        other = AddressFactory(city='Quetta')

        auth_client.patch(ADDRESS_URL, {'city': 'Karachi'})

        other.refresh_from_db()
        assert other.city == 'Quetta'

    def test_patch_without_an_address_returns_404(self, auth_client):
        response = auth_client.patch(ADDRESS_URL, {'city': 'Karachi'})

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_patch_rejects_malformed_phone_number(self, auth_client, user):
        address = AddressFactory(user=user)
        original_phone = str(address.phone_number)

        response = auth_client.patch(
            ADDRESS_URL, {'phone_number': '+1 202 555 0123 ext. 5'}
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        address.refresh_from_db()
        assert str(address.phone_number) == original_phone

    def test_put_is_not_allowed(self, auth_client, user):
        AddressFactory(user=user)

        response = auth_client.put(ADDRESS_URL, PAYLOAD)

        assert response.status_code == status.HTTP_405_METHOD_NOT_ALLOWED


class TestAddressDelete:
    def test_soft_deletes_own_address(self, auth_client, user):
        address = AddressFactory(user=user)
        other = AddressFactory()

        response = auth_client.delete(ADDRESS_URL)

        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert Address.all_objects.get(pk=address.pk).is_deleted
        other.refresh_from_db()
        assert not other.is_deleted

    def test_without_an_address_returns_404(self, auth_client):
        response = auth_client.delete(ADDRESS_URL)

        assert response.status_code == status.HTTP_404_NOT_FOUND
