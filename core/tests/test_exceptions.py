import pytest
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework import status
from rest_framework.exceptions import NotAuthenticated, ValidationError

from core.exceptions import ConflictError, CooldownError, api_exception_handler


class HandlerTest:
    def handle(self, exc):
        return api_exception_handler(exc, {})


class TestDjangoValidationError(HandlerTest):
    def test_field_errors_become_a_400_per_field(self):
        response = self.handle(
            DjangoValidationError({'otp': 'Invalid or expired code.'})
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.data == {'otp': ['Invalid or expired code.']}

    def test_plain_errors_become_non_field_errors(self):
        response = self.handle(DjangoValidationError('Nothing to check out.'))

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.data == {'non_field_errors': ['Nothing to check out.']}

    def test_keeps_every_message(self):
        response = self.handle(
            DjangoValidationError(
                {'username': ['Too short.', 'Already taken.']}
            )
        )

        assert response.data == {'username': ['Too short.', 'Already taken.']}


class TestCooldownError(HandlerTest):
    def test_becomes_a_429_with_retry_after(self):
        response = self.handle(CooldownError(wait=42))

        assert response.status_code == status.HTTP_429_TOO_MANY_REQUESTS
        assert response['Retry-After'] == '42'
        assert '42 seconds' in response.data['detail']


class TestConflictError(HandlerTest):
    def test_becomes_a_409_with_its_message(self):
        response = self.handle(ConflictError('Prices changed.'))

        assert response.status_code == status.HTTP_409_CONFLICT
        assert response.data == {'detail': 'Prices changed.'}

    def test_has_a_default_message(self):
        response = self.handle(ConflictError())

        assert response.data == {
            'detail': 'The request conflicts with the current state.'
        }


class TestOtherExceptions(HandlerTest):
    @pytest.mark.parametrize(
        ('exc', 'expected_status'),
        [
            (ValidationError({'name': ['Required.']}), 400),
            (NotAuthenticated(), 401),
            (Http404(), 404),
        ],
    )
    def test_drf_handling_is_unchanged(self, exc, expected_status):
        assert self.handle(exc).status_code == expected_status

    @pytest.mark.parametrize('exc', [ValueError('bug'), KeyError('missing')])
    def test_unknown_errors_are_left_to_django(self, exc):
        assert self.handle(exc) is None
