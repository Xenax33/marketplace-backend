import pytest
from django.conf import settings

from core.tests.helpers import run_in_parallel
from users.models import OTP
from users.tests.helpers import code_in, wrong_code

pytestmark = pytest.mark.django_db(transaction=True)

EMAIL = 'racer@example.com'
PARALLEL_REQUESTS = 8
LOGIN = OTP.Purpose.LOGIN


class OTPConcurrencyTest:
    @pytest.fixture(autouse=True)
    def set_up(self, mailoutbox):
        self.outbox = mailoutbox

    def issue_and_get_code(self):
        OTP.objects.issue(EMAIL, LOGIN)
        return code_in(self.outbox[-1])


class TestIssueOTPConcurrency(OTPConcurrencyTest):
    def test_parallel_requests_send_only_one_code(self):
        outcomes = run_in_parallel(
            *[lambda: OTP.objects.issue(EMAIL, LOGIN)] * PARALLEL_REQUESTS
        )

        assert outcomes.count('ok') == 1
        assert outcomes.count('CooldownError') == PARALLEL_REQUESTS - 1
        assert OTP.objects.count() == 1
        assert len(self.outbox) == 1

    def test_other_emails_and_purposes_are_not_blocked(self):
        OTP.objects.issue(EMAIL, LOGIN)

        OTP.objects.issue('other@example.com', LOGIN)
        OTP.objects.issue(EMAIL, OTP.Purpose.SIGNUP)

        assert OTP.objects.count() == 3


class TestVerifyOTPConcurrency(OTPConcurrencyTest):
    def test_correct_code_is_accepted_only_once(self):
        code = self.issue_and_get_code()

        outcomes = run_in_parallel(
            *[lambda: OTP.objects.verify(EMAIL, LOGIN, code)]
            * PARALLEL_REQUESTS
        )

        assert outcomes.count('ok') == 1
        assert outcomes.count('ValidationError') == PARALLEL_REQUESTS - 1

    def test_parallel_wrong_guesses_never_exceed_max_attempts(self):
        guess = wrong_code(self.issue_and_get_code())

        outcomes = run_in_parallel(
            *[lambda: OTP.objects.verify(EMAIL, LOGIN, guess)]
            * PARALLEL_REQUESTS
        )

        assert outcomes == ['ValidationError'] * PARALLEL_REQUESTS
        assert OTP.objects.get().attempts == settings.OTP_MAX_ATTEMPTS
