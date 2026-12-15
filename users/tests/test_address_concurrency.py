import threading

import pytest
from django.core.exceptions import ValidationError
from django.db import connection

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
        barrier = threading.Barrier(PARALLEL_REQUESTS)
        outcomes = []

        def create_address():
            try:
                barrier.wait()
                Address.objects.create_for_user(user, **ADDRESS_FIELDS)
                outcomes.append('created')
            except ValidationError:
                outcomes.append('rejected')
            finally:
                connection.close()

        threads = [
            threading.Thread(target=create_address)
            for _ in range(PARALLEL_REQUESTS)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        assert outcomes.count('created') == 1
        assert outcomes.count('rejected') == PARALLEL_REQUESTS - 1
        assert Address.objects.filter(user=user).count() == 1
