from django.conf import settings


def wrong_code(code):
    length = settings.OTP_LENGTH
    return f'{(int(code) + 1) % 10**length:0{length}d}'
