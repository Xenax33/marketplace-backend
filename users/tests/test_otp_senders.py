import logging

import pytest
from phonenumber_field.phonenumber import PhoneNumber

from users import otp_senders
from users.otp_senders import ConsoleOTPSender, TwilioOTPSender


class TestConsoleOTPSender:
    def test_logs_code(self, caplog):
        with caplog.at_level(logging.INFO, logger='users.otp_senders'):
            ConsoleOTPSender().send('+14155550199', '123456')

        assert 'OTP for +14155550199: 123456' in caplog.text


class FakeTwilioClient:
    instances = []

    def __init__(self, account_sid, auth_token):
        self.credentials = (account_sid, auth_token)
        self.sent = []
        self.messages = self
        self.instances.append(self)

    def create(self, **message):
        self.sent.append(message)


class TestTwilioOTPSender:
    @pytest.fixture(autouse=True)
    def twilio(self, settings, monkeypatch):
        settings.TWILIO_ACCOUNT_SID = 'AC-test'
        settings.TWILIO_AUTH_TOKEN = 'token-test'
        settings.TWILIO_FROM_NUMBER = '+15005550006'
        FakeTwilioClient.instances.clear()
        monkeypatch.setattr(otp_senders, 'Client', FakeTwilioClient)

    def test_sends_code_by_sms_from_configured_number(self):
        TwilioOTPSender().send('+14155550199', '123456')

        client = FakeTwilioClient.instances[-1]
        assert client.credentials == ('AC-test', 'token-test')
        assert client.sent == [
            {
                'to': '+14155550199',
                'from_': '+15005550006',
                'body': 'Your Marketplace verification code is 123456.',
            }
        ]

    def test_sends_phone_number_objects_in_e164(self):
        TwilioOTPSender().send(PhoneNumber.from_string('+1 415 555 0199'), '1')

        assert FakeTwilioClient.instances[-1].sent[0]['to'] == '+14155550199'
