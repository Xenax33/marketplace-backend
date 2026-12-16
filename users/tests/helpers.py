import re

from django.conf import settings

CODE_PATTERN = re.compile(rf'\b(\d{{{settings.OTP_LENGTH}}})\b')


def wrong_code(code):
    length = settings.OTP_LENGTH
    return f'{(int(code) + 1) % 10**length:0{length}d}'


def code_in(message):
    return CODE_PATTERN.search(message.body).group(1)
