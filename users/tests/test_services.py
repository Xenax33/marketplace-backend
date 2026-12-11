import pytest
import time_machine
from django.conf import settings
from django.utils import timezone
from rest_framework.exceptions import Throttled, ValidationError

from users import services
from users.models import PhoneOTP
from users.tests.factories import UserFactory
from users.tests.helpers import wrong_code

pytestmark = pytest.mark.django_db

PHONE_NUMBER = '+14155550199'
SIGNUP = PhoneOTP.Purpose.SIGNUP


def send_and_get_code(otp_outbox):
    services.send_otp(PHONE_NUMBER, SIGNUP)
    return otp_outbox[-1][1]


def test_send_otp_stores_hash_and_sends_code(otp_outbox):
    code = send_and_get_code(otp_outbox)

    otp = PhoneOTP.objects.get(phone_number=PHONE_NUMBER)
    assert len(code) == settings.OTP_LENGTH
    assert code.isdigit()
    assert otp.code_hash == services.hash_otp(code)
    assert code not in otp.code_hash


def test_send_otp_within_cooldown_is_throttled(otp_outbox):
    send_and_get_code(otp_outbox)

    with pytest.raises(Throttled, match='Expected available in 60 seconds'):
        services.send_otp(PHONE_NUMBER, SIGNUP)


def test_send_otp_after_cooldown_sends_new_code(otp_outbox):
    send_and_get_code(otp_outbox)
    later = timezone.now() + settings.OTP_RESEND_COOLDOWN

    with time_machine.travel(later):
        services.send_otp(PHONE_NUMBER, SIGNUP)

    assert len(otp_outbox) == 2


def test_verify_otp_with_correct_code_marks_it_used(otp_outbox):
    code = send_and_get_code(otp_outbox)

    services.verify_otp(PHONE_NUMBER, SIGNUP, code)

    assert PhoneOTP.objects.get().verified_at is not None


def test_verify_otp_with_wrong_code_counts_attempt(otp_outbox):
    code = send_and_get_code(otp_outbox)

    with pytest.raises(ValidationError, match='Invalid or expired code'):
        services.verify_otp(PHONE_NUMBER, SIGNUP, wrong_code(code))

    assert PhoneOTP.objects.get().attempts == 1


def test_verify_otp_rejects_used_code(otp_outbox):
    code = send_and_get_code(otp_outbox)
    services.verify_otp(PHONE_NUMBER, SIGNUP, code)

    with pytest.raises(ValidationError, match='Invalid or expired code'):
        services.verify_otp(PHONE_NUMBER, SIGNUP, code)


def test_verify_otp_rejects_expired_code(otp_outbox):
    code = send_and_get_code(otp_outbox)
    expired_at = timezone.now() + settings.OTP_EXPIRY

    with (
        time_machine.travel(expired_at),
        pytest.raises(ValidationError, match='Invalid or expired code'),
    ):
        services.verify_otp(PHONE_NUMBER, SIGNUP, code)


def test_verify_otp_locks_after_max_attempts(otp_outbox):
    code = send_and_get_code(otp_outbox)
    PhoneOTP.objects.update(attempts=settings.OTP_MAX_ATTEMPTS)

    with pytest.raises(ValidationError, match='Invalid or expired code'):
        services.verify_otp(PHONE_NUMBER, SIGNUP, code)


def test_verify_otp_rejects_older_code_after_new_one_sent(otp_outbox):
    old_code = send_and_get_code(otp_outbox)
    later = timezone.now() + settings.OTP_RESEND_COOLDOWN

    with time_machine.travel(later):
        services.send_otp(PHONE_NUMBER, SIGNUP)
        with pytest.raises(ValidationError, match='Invalid or expired code'):
            services.verify_otp(PHONE_NUMBER, SIGNUP, old_code)


def test_verify_otp_rejects_other_purpose(otp_outbox):
    code = send_and_get_code(otp_outbox)

    with pytest.raises(ValidationError, match='Invalid or expired code'):
        services.verify_otp(PHONE_NUMBER, PhoneOTP.Purpose.LOGIN, code)


def test_generate_otp_is_zero_padded(monkeypatch):
    monkeypatch.setattr(services.secrets, 'randbelow', lambda _: 42)

    assert services.generate_otp() == '000042'


def test_register_user_turns_username_collision_into_400():
    UserFactory(username='taken')

    with pytest.raises(ValidationError, match='just registered'):
        services.register_user(PHONE_NUMBER, 'taken', 'Marketplace-2026!')
