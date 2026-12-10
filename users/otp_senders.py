import logging

logger = logging.getLogger(__name__)


class ConsoleOTPSender:
    def send(self, phone_number, code):
        logger.info('OTP for %s: %s', phone_number, code)
