import pytest

from core.tests.helpers import run_in_parallel
from users.models import Address
from users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db(transaction=True)

PARALLEL_REQUESTS = 8
ADDRESS_FIELDS = {
    'full_name': 'Saad Akbar',
    'phone_number': '+923001234567',
    'line1': '12 Mall Road',
    'city': 'Lahore',
    'country': 'PK',
}


class TestAddressCreateConcurrency:
    def test_parallel_creates_store_only_one_address(self):
        user = UserFactory()

        outcomes = run_in_parallel(
            *[lambda: Address.objects.create_for_user(user, **ADDRESS_FIELDS)]
            * PARALLEL_REQUESTS
        )

        assert outcomes.count('ok') == 1
        assert outcomes.count('ValidationError') == PARALLEL_REQUESTS - 1
        assert Address.objects.filter(user=user).count() == 1
