from rest_framework import status
from rest_framework.exceptions import APIException


class CheckoutConflictError(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = 'Your cart changed during checkout. Please review it.'
    default_code = 'checkout_conflict'
