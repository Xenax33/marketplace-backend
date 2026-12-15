import threading

import pytest
from django.db import connection
from rest_framework.exceptions import Throttled

from users import services
from users.models import PhoneOTP

pytestmark = pytest.mark.django_db(transaction=True)

PHONE_NUMBER = '+14155550189'
PARALLEL_REQUESTS = 8


def send_in_parallel(count):
    barrier = threading.Barrier(count)
    outcomes = []

    def request_code():
        try:
            barrier.wait()
            services.send_otp(PHONE_NUMBER, PhoneOTP.Purpose.LOGIN)
            outcomes.append('sent')
        except Throttled:
            outcomes.append('throttled')
        finally:
            connection.close()

    threads = [threading.Thread(target=request_code) for _ in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return outcomes


class TestSendOTPConcurrency:
    def test_parallel_requests_send_only_one_code(self, otp_outbox):
        outcomes = send_in_parallel(PARALLEL_REQUESTS)

        assert outcomes.count('sent') == 1
        assert outcomes.count('throttled') == PARALLEL_REQUESTS - 1
        assert PhoneOTP.objects.count() == 1
        assert len(otp_outbox) == 1

    def test_other_phone_numbers_are_not_blocked(self, otp_outbox):
        services.send_otp(PHONE_NUMBER, PhoneOTP.Purpose.LOGIN)

        services.send_otp('+14155550190', PhoneOTP.Purpose.LOGIN)
        services.send_otp(PHONE_NUMBER, PhoneOTP.Purpose.SIGNUP)

        assert PhoneOTP.objects.count() == 3
