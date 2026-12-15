from datetime import timedelta

import pytest
import time_machine
from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils import timezone

from core.exceptions import CooldownError
from users import models
from users.models import OTP
from users.tests.helpers import wrong_code

pytestmark = pytest.mark.django_db

PHONE_NUMBER = '+14155550199'
SIGNUP = OTP.Purpose.SIGNUP
LOGIN = OTP.Purpose.LOGIN


def issue_and_get_code(otp_outbox, purpose=SIGNUP):
    OTP.objects.issue(PHONE_NUMBER, purpose)
    return otp_outbox[-1][1]


class TestOTPIssue:
    def test_stores_hash_and_sends_code(self, otp_outbox):
        with time_machine.travel('2030-01-01 10:00', tick=False):
            code = issue_and_get_code(otp_outbox)

        otp = OTP.objects.get(phone_number=PHONE_NUMBER)
        assert otp.purpose == SIGNUP
        assert otp.code_hash == OTP.hash_code(code)
        assert code not in otp.code_hash
        assert otp.attempts == 0
        assert otp.verified_at is None
        assert otp.expires_at == otp.created_at + settings.OTP_EXPIRY

    def test_within_cooldown_raises_with_wait(self, otp_outbox):
        issue_and_get_code(otp_outbox)

        with pytest.raises(CooldownError, match='60 seconds') as error:
            OTP.objects.issue(PHONE_NUMBER, SIGNUP)

        assert error.value.wait == 60
        assert OTP.objects.count() == 1
        assert len(otp_outbox) == 1

    def test_wait_counts_down(self, otp_outbox):
        issue_and_get_code(otp_outbox)

        with (
            time_machine.travel(timezone.now() + timedelta(seconds=45)),
            pytest.raises(CooldownError, match='15 seconds'),
        ):
            OTP.objects.issue(PHONE_NUMBER, SIGNUP)

    def test_after_cooldown_sends_new_code(self, otp_outbox):
        issue_and_get_code(otp_outbox)

        with time_machine.travel(
            timezone.now() + settings.OTP_RESEND_COOLDOWN
        ):
            OTP.objects.issue(PHONE_NUMBER, SIGNUP)

        assert len(otp_outbox) == 2
        assert OTP.objects.count() == 2

    def test_cooldown_is_per_purpose(self, otp_outbox):
        issue_and_get_code(otp_outbox, SIGNUP)

        issue_and_get_code(otp_outbox, LOGIN)

        assert OTP.objects.count() == 2


class TestOTPVerify:
    def test_correct_code_marks_it_used(self, otp_outbox):
        code = issue_and_get_code(otp_outbox)

        OTP.objects.verify(PHONE_NUMBER, SIGNUP, code)

        otp = OTP.objects.get()
        assert otp.verified_at is not None
        assert otp.attempts == 0

    def test_wrong_code_counts_attempt(self, otp_outbox):
        code = issue_and_get_code(otp_outbox)

        with pytest.raises(ValidationError, match='Invalid or expired code'):
            OTP.objects.verify(PHONE_NUMBER, SIGNUP, wrong_code(code))

        otp = OTP.objects.get()
        assert otp.attempts == 1
        assert otp.verified_at is None

    def test_error_is_on_the_otp_field(self, otp_outbox):
        code = issue_and_get_code(otp_outbox)

        with pytest.raises(ValidationError, match='otp') as error:
            OTP.objects.verify(PHONE_NUMBER, SIGNUP, wrong_code(code))

        assert error.value.message_dict == {
            'otp': ['Invalid or expired code.']
        }

    def test_rejects_used_code(self, otp_outbox):
        code = issue_and_get_code(otp_outbox)
        OTP.objects.verify(PHONE_NUMBER, SIGNUP, code)

        with pytest.raises(ValidationError, match='Invalid or expired code'):
            OTP.objects.verify(PHONE_NUMBER, SIGNUP, code)

    def test_rejects_expired_code(self, otp_outbox):
        code = issue_and_get_code(otp_outbox)

        with (
            time_machine.travel(timezone.now() + settings.OTP_EXPIRY),
            pytest.raises(ValidationError, match='Invalid or expired code'),
        ):
            OTP.objects.verify(PHONE_NUMBER, SIGNUP, code)

    def test_accepts_code_just_before_expiry(self, otp_outbox):
        code = issue_and_get_code(otp_outbox)
        almost_expired = (
            timezone.now() + settings.OTP_EXPIRY - timedelta(seconds=1)
        )

        with time_machine.travel(almost_expired):
            OTP.objects.verify(PHONE_NUMBER, SIGNUP, code)

    def test_locks_after_max_attempts(self, otp_outbox):
        code = issue_and_get_code(otp_outbox)
        OTP.objects.update(attempts=settings.OTP_MAX_ATTEMPTS)

        with pytest.raises(ValidationError, match='Invalid or expired code'):
            OTP.objects.verify(PHONE_NUMBER, SIGNUP, code)

        assert OTP.objects.get().attempts == settings.OTP_MAX_ATTEMPTS

    def test_accepts_correct_code_on_last_attempt(self, otp_outbox):
        code = issue_and_get_code(otp_outbox)
        OTP.objects.update(attempts=settings.OTP_MAX_ATTEMPTS - 1)

        OTP.objects.verify(PHONE_NUMBER, SIGNUP, code)

        assert OTP.objects.get().verified_at is not None

    def test_rejects_older_code_after_new_one_sent(self, otp_outbox):
        old_code = issue_and_get_code(otp_outbox)

        with time_machine.travel(
            timezone.now() + settings.OTP_RESEND_COOLDOWN
        ):
            OTP.objects.issue(PHONE_NUMBER, SIGNUP)
            with pytest.raises(
                ValidationError, match='Invalid or expired code'
            ):
                OTP.objects.verify(PHONE_NUMBER, SIGNUP, old_code)

    def test_rejects_other_purpose(self, otp_outbox):
        code = issue_and_get_code(otp_outbox)

        with pytest.raises(ValidationError, match='Invalid or expired code'):
            OTP.objects.verify(PHONE_NUMBER, LOGIN, code)

    def test_rejects_when_no_code_was_sent(self):
        with pytest.raises(ValidationError, match='Invalid or expired code'):
            OTP.objects.verify(PHONE_NUMBER, SIGNUP, '123456')

    def test_ignores_soft_deleted_code(self, otp_outbox):
        code = issue_and_get_code(otp_outbox)
        OTP.objects.get().soft_delete()

        with pytest.raises(ValidationError, match='Invalid or expired code'):
            OTP.objects.verify(PHONE_NUMBER, SIGNUP, code)


class TestOTPGenerateCode:
    def test_is_zero_padded(self, monkeypatch):
        monkeypatch.setattr(models.secrets, 'randbelow', lambda _: 42)

        assert OTP.generate_code() == '000042'

    def test_has_configured_length_and_only_digits(self):
        code = OTP.generate_code()

        assert len(code) == settings.OTP_LENGTH
        assert code.isdigit()


class TestOTPHashCode:
    def test_same_code_gives_same_hash(self):
        assert OTP.hash_code('123456') == OTP.hash_code('123456')

    def test_different_codes_give_different_hashes(self):
        assert OTP.hash_code('123456') != OTP.hash_code('123457')

    def test_is_a_sha256_hex_digest(self):
        assert len(OTP.hash_code('123456')) == 64


class TestOTPMatches:
    def test_matches_its_own_code(self):
        assert OTP(code_hash=OTP.hash_code('123456')).matches('123456')

    @pytest.mark.parametrize('code', ['123457', '000000', '', '1234567'])
    def test_rejects_other_codes(self, code):
        assert not OTP(code_hash=OTP.hash_code('123456')).matches(code)


class TestOTPIsUsable:
    def build(self, **overrides):
        now = timezone.now()
        fields = {
            'expires_at': now + settings.OTP_EXPIRY,
            'attempts': 0,
            'verified_at': None,
            **overrides,
        }
        return OTP(**fields), now

    def test_fresh_code_is_usable(self):
        otp, now = self.build()

        assert otp.is_usable(now)

    @pytest.mark.parametrize(
        'overrides',
        [
            {'verified_at': timezone.now()},
            {'expires_at': timezone.now() - timedelta(seconds=1)},
            {'attempts': settings.OTP_MAX_ATTEMPTS},
        ],
    )
    def test_used_expired_or_locked_code_is_not_usable(self, overrides):
        otp, now = self.build(**overrides)

        assert not otp.is_usable(now)


class TestOTPStr:
    def test_shows_phone_number_and_purpose(self):
        otp = OTP(phone_number=PHONE_NUMBER, purpose=SIGNUP)

        assert str(otp) == f'{PHONE_NUMBER} (signup)'
