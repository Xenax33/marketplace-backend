from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import status
from rest_framework.exceptions import APIException, Throttled, ValidationError
from rest_framework.serializers import as_serializer_error
from rest_framework.views import exception_handler


class ConflictError(Exception):
    default_message = 'The request conflicts with the current state.'

    def __init__(self, message=None):
        self.message = message or self.default_message
        super().__init__(self.message)


class Conflict(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = 'conflict'


class CooldownError(Exception):
    def __init__(self, wait):
        super().__init__(f'Try again in {wait} seconds.')
        self.wait = wait


def api_exception_handler(exc, context):
    if isinstance(exc, DjangoValidationError):
        exc = ValidationError(as_serializer_error(exc))
    elif isinstance(exc, CooldownError):
        exc = Throttled(wait=exc.wait)
    elif isinstance(exc, ConflictError):
        exc = Conflict(exc.message)
    return exception_handler(exc, context)
