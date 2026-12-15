from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework.exceptions import Throttled, ValidationError
from rest_framework.serializers import as_serializer_error
from rest_framework.views import exception_handler


class CooldownError(Exception):
    def __init__(self, wait):
        super().__init__(f'Try again in {wait} seconds.')
        self.wait = wait


def api_exception_handler(exc, context):
    if isinstance(exc, DjangoValidationError):
        exc = ValidationError(as_serializer_error(exc))
    elif isinstance(exc, CooldownError):
        exc = Throttled(wait=exc.wait)
    return exception_handler(exc, context)
