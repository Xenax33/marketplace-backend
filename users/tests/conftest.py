import pytest

from users.tests.fakes import FakeOTPSender


@pytest.fixture(autouse=True)
def otp_outbox(settings):
    settings.OTP_SENDER = 'users.tests.fakes.FakeOTPSender'
    FakeOTPSender.outbox.clear()
    return FakeOTPSender.outbox
