import threading

import pytest
from django.db import connection

from users.models import Address
from users.serializers import AddressSerializer
from users.tests.factories import AddressFactory, UserFactory

pytestmark = pytest.mark.django_db(transaction=True)

PARALLEL_REQUESTS = 4
PAYLOAD = {
    'full_name': 'Saad Akbar',
    'phone_number': '+923001234567',
    'line1': '12 Mall Road',
    'city': 'Lahore',
    'country': 'PK',
}


def run_in_parallel(*jobs):
    barrier = threading.Barrier(len(jobs))

    def run(job):
        try:
            barrier.wait()
            job()
        finally:
            connection.close()

    threads = [threading.Thread(target=run, args=(job,)) for job in jobs]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()


def save_address(user, data, instance=None):
    serializer = AddressSerializer(instance, data=data, partial=bool(instance))
    serializer.is_valid(raise_exception=True)
    serializer.save(user=user)


class TestAddressConcurrency:
    def test_parallel_first_addresses_get_one_default(self):
        user = UserFactory()

        run_in_parallel(
            *[lambda: save_address(user, PAYLOAD)] * PARALLEL_REQUESTS
        )

        addresses = Address.objects.filter(user=user)
        assert addresses.count() == PARALLEL_REQUESTS
        assert addresses.filter(is_default=True).count() == 1

    def test_parallel_make_default_requests_leave_one_default(self):
        user = UserFactory()
        addresses = AddressFactory.create_batch(PARALLEL_REQUESTS, user=user)

        run_in_parallel(
            *[
                lambda address=address: save_address(
                    user, {'is_default': True}, instance=address
                )
                for address in addresses
            ]
        )

        assert Address.objects.filter(user=user, is_default=True).count() == 1
