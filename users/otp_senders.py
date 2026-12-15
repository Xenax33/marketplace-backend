import logging

from django.conf import settings
from twilio.rest import Client

logger = logging.getLogger(__name__)


class ConsoleOTPSender:
    def send(self, phone_number, code):
        logger.info('OTP for %s: %s', phone_number, code)


class TwilioOTPSender:
    def send(self, phone_number, code):
        client = Client(
            settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN
        )
        client.messages.create(
            to=str(phone_number),
            from_=settings.TWILIO_FROM_NUMBER,
            body=f'Your Marketplace verification code is {code}.',
        )
