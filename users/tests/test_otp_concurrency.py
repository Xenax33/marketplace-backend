import threading

import pytest
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import connection

from core.exceptions import CooldownError
from users.models import OTP
from users.tests.helpers import wrong_code

pytestmark = pytest.mark.django_db(transaction=True)

PHONE_NUMBER = '+14155550189'
PARALLEL_REQUESTS = 8


def send_in_parallel(count):
    barrier = threading.Barrier(count)
    outcomes = []

    def request_code():
        try:
            barrier.wait()
            OTP.objects.issue(PHONE_NUMBER, OTP.Purpose.LOGIN)
            outcomes.append('sent')
        except CooldownError:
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
        assert OTP.objects.count() == 1
        assert len(otp_outbox) == 1

    def test_other_phone_numbers_are_not_blocked(self, otp_outbox):
        OTP.objects.issue(PHONE_NUMBER, OTP.Purpose.LOGIN)

        OTP.objects.issue('+14155550190', OTP.Purpose.LOGIN)
        OTP.objects.issue(PHONE_NUMBER, OTP.Purpose.SIGNUP)

        assert OTP.objects.count() == 3


def verify_in_parallel(codes):
    barrier = threading.Barrier(len(codes))
    outcomes = []

    def verify_code(code):
        try:
            barrier.wait()
            OTP.objects.verify(PHONE_NUMBER, OTP.Purpose.LOGIN, code)
            outcomes.append('verified')
        except ValidationError:
            outcomes.append('rejected')
        finally:
            connection.close()

    threads = [
        threading.Thread(target=verify_code, args=(code,)) for code in codes
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return outcomes


class TestVerifyOTPConcurrency:
    def test_correct_code_is_accepted_only_once(self, otp_outbox):
        OTP.objects.issue(PHONE_NUMBER, OTP.Purpose.LOGIN)
        code = otp_outbox[-1][1]

        outcomes = verify_in_parallel([code] * PARALLEL_REQUESTS)

        assert outcomes.count('verified') == 1
        assert outcomes.count('rejected') == PARALLEL_REQUESTS - 1

    def test_parallel_wrong_guesses_never_exceed_max_attempts(
        self, otp_outbox
    ):
        OTP.objects.issue(PHONE_NUMBER, OTP.Purpose.LOGIN)
        guess = wrong_code(otp_outbox[-1][1])

        outcomes = verify_in_parallel([guess] * PARALLEL_REQUESTS)

        assert outcomes == ['rejected'] * PARALLEL_REQUESTS
        assert OTP.objects.get().attempts == settings.OTP_MAX_ATTEMPTS
