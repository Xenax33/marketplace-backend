import pytest
from django.urls import reverse
from rest_framework import status

from users.models import User
from users.tests.factories import UserFactory
from users.tests.helpers import wrong_code

pytestmark = pytest.mark.django_db

PHONE_NUMBER = '+14155550199'
STRONG_PASSWORD = 'Marketplace-2026!'
REJECTED_PHONE_INPUTS = [
    '+1415555abcd',
    '+1-800-FLOWERS',
    '+1 415 555 0199 ext. 5',
    '+1 415 555 0199 #5',
    '+1 415 555 0199!!',
    '++14155550199',
    '4155550199',
    '+1415555019',
    '+141555501991234',
    '+999 1234567',
    '<script>',
]


def signup(api_client, **overrides):
    payload = {
        'phone_number': PHONE_NUMBER,
        'username': 'newuser',
        'password': STRONG_PASSWORD,
        **overrides,
    }
    return api_client.post(reverse('signup'), payload, format='json')


def verify(api_client, url_name, phone_number, code):
    return api_client.post(
        reverse(url_name),
        {'phone_number': str(phone_number), 'otp': code},
        format='json',
    )


def request_login(api_client, phone_number):
    return api_client.post(
        reverse('login'), {'phone_number': str(phone_number)}, format='json'
    )


def last_code(otp_outbox):
    return otp_outbox[-1][1]


class TestSignup:
    def test_creates_unverified_user_and_sends_code(
        self, api_client, otp_outbox
    ):
        response = signup(api_client)

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data == {
            'phone_number': PHONE_NUMBER,
            'username': 'newuser',
        }
        user = User.objects.get(phone_number=PHONE_NUMBER)
        assert user.phone_verified_at is None
        assert user.check_password(STRONG_PASSWORD)
        assert otp_outbox[0][0] == PHONE_NUMBER

    def test_rejects_registered_phone_number(self, api_client):
        UserFactory(phone_number=PHONE_NUMBER)

        response = signup(api_client)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'Please log in' in str(response.data['phone_number'])

    def test_rejects_phone_number_of_soft_deleted_account(self, api_client):
        UserFactory(phone_number=PHONE_NUMBER).soft_delete()

        response = signup(api_client)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'Please log in' in str(response.data['phone_number'])

    def test_overwrites_unverified_account(self, api_client):
        UserFactory(phone_number=PHONE_NUMBER, unverified=True)

        response = signup(api_client, username='renamed')

        assert response.status_code == status.HTTP_201_CREATED
        user = User.objects.get(phone_number=PHONE_NUMBER)
        assert user.username == 'renamed'
        assert user.check_password(STRONG_PASSWORD)

    def test_never_overwrites_unverified_staff_account(self, api_client):
        staff = UserFactory(
            phone_number=PHONE_NUMBER, unverified=True, is_staff=True
        )

        response = signup(api_client)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'Please log in' in str(response.data['phone_number'])
        staff.refresh_from_db()
        assert not staff.check_password(STRONG_PASSWORD)

    def test_rejects_unverified_disabled_account(self, api_client):
        UserFactory(
            phone_number=PHONE_NUMBER, unverified=True, is_active=False
        )

        response = signup(api_client)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'disabled' in str(response.data['phone_number'])

    def test_rejects_taken_username_case_insensitively(self, api_client):
        UserFactory(username='TakenName')

        response = signup(api_client, username='takenname')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'already taken' in str(response.data['username'])

    def test_rejects_username_of_soft_deleted_account(self, api_client):
        UserFactory(username='ghost').soft_delete()

        response = signup(api_client, username='ghost')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'already taken' in str(response.data['username'])

    @pytest.mark.parametrize('username', ['me', 'ME'])
    def test_rejects_reserved_username(self, api_client, username):
        response = signup(api_client, username=username)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.data == {'username': ['This username is reserved.']}
        assert not User.all_objects.exists()

    def test_rejects_weak_password(self, api_client):
        response = signup(api_client, password='12345678')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'password' in response.data

    def test_rejects_invalid_phone_number(self, api_client):
        response = signup(api_client, phone_number='12345')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'phone_number' in response.data

    @pytest.mark.parametrize(
        ('raw', 'stored'),
        [
            ('+1 (415) 555-0199', PHONE_NUMBER),
            ('+1.415.555.0199', PHONE_NUMBER),
            ('+1-415-555-0199', PHONE_NUMBER),
            ('+1/415/555/0199', PHONE_NUMBER),
            (' +14155550199 ', PHONE_NUMBER),
            ('+92 300 1234567', '+923001234567'),
        ],
    )
    def test_normalizes_phone_number_formats(self, api_client, raw, stored):
        response = signup(api_client, phone_number=raw)

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data['phone_number'] == stored
        assert User.objects.filter(phone_number=stored).exists()

    @pytest.mark.parametrize('raw', REJECTED_PHONE_INPUTS)
    def test_rejects_malformed_phone_number(self, api_client, raw):
        response = signup(api_client, phone_number=raw)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {'phone_number'}
        assert not User.all_objects.exists()

    def test_rejects_letters_and_extensions_with_a_clear_message(
        self, api_client
    ):
        response = signup(api_client, phone_number='+1 415 555 0199 ext. 5')

        assert 'country code followed by digits' in str(
            response.data['phone_number']
        )

    @pytest.mark.parametrize('blank', ['', '   '])
    def test_rejects_blank_phone_number(self, api_client, blank):
        response = signup(api_client, phone_number=blank)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'blank' in str(response.data['phone_number'])

    def test_requires_all_fields(self, api_client):
        response = api_client.post(reverse('signup'), {}, format='json')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {'phone_number', 'username', 'password'}

    @pytest.mark.parametrize('username', ['new user', 'new!user', 'a' * 151])
    def test_rejects_invalid_username(self, api_client, username):
        response = signup(api_client, username=username)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {'username'}

    def test_resend_within_cooldown_is_throttled(self, api_client):
        signup(api_client)

        response = signup(api_client)

        assert response.status_code == status.HTTP_429_TOO_MANY_REQUESTS


class TestSignupVerify:
    def test_verifies_phone_and_returns_tokens(self, api_client, otp_outbox):
        signup(api_client)

        response = verify(
            api_client, 'signup_verify', PHONE_NUMBER, last_code(otp_outbox)
        )

        assert response.status_code == status.HTTP_200_OK
        assert set(response.data) == {'access', 'refresh'}
        user = User.objects.get(phone_number=PHONE_NUMBER)
        assert user.phone_verified_at is not None
        assert user.last_login is not None

    def test_rejects_wrong_code(self, api_client, otp_outbox):
        signup(api_client)
        code = last_code(otp_outbox)

        response = verify(
            api_client, 'signup_verify', PHONE_NUMBER, wrong_code(code)
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'otp' in response.data

    def test_rejects_non_digit_code(self, api_client):
        response = verify(api_client, 'signup_verify', PHONE_NUMBER, 'abcdef')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'otp' in response.data

    @pytest.mark.parametrize('code', ['12345', '1234567', ''])
    def test_rejects_code_of_wrong_length(self, api_client, code):
        response = verify(api_client, 'signup_verify', PHONE_NUMBER, code)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {'otp'}

    def test_rejects_code_without_pending_signup(self, api_client):
        response = verify(api_client, 'signup_verify', PHONE_NUMBER, '123456')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'Invalid or expired code' in str(response.data['otp'])


class TestLogin:
    def test_sends_code_to_verified_user(self, api_client, user, otp_outbox):
        response = request_login(api_client, user.phone_number)

        assert response.status_code == status.HTTP_200_OK
        assert otp_outbox[0][0] == str(user.phone_number)

    def test_rejects_unknown_phone_number(self, api_client):
        response = request_login(api_client, PHONE_NUMBER)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'Please sign up' in str(response.data['phone_number'])

    def test_rejects_unverified_user(self, api_client):
        user = UserFactory(unverified=True)

        response = request_login(api_client, user.phone_number)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'Please sign up' in str(response.data['phone_number'])

    def test_rejects_disabled_user(self, api_client):
        user = UserFactory(is_active=False)

        response = request_login(api_client, user.phone_number)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'disabled' in str(response.data['phone_number'])

    def test_accepts_formatted_number_of_registered_user(
        self, api_client, user, otp_outbox
    ):
        digits = str(user.phone_number)
        formatted = f'+1 ({digits[2:5]}) {digits[5:8]}-{digits[8:]}'

        response = request_login(api_client, formatted)

        assert response.status_code == status.HTTP_200_OK
        assert otp_outbox[0][0] == str(user.phone_number)

    @pytest.mark.parametrize('raw', REJECTED_PHONE_INPUTS)
    def test_rejects_malformed_phone_number(self, api_client, raw, otp_outbox):
        response = request_login(api_client, raw)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {'phone_number'}
        assert otp_outbox == []

    def test_resend_within_cooldown_is_throttled(
        self, api_client, user, otp_outbox
    ):
        request_login(api_client, user.phone_number)

        response = request_login(api_client, user.phone_number)

        assert response.status_code == status.HTTP_429_TOO_MANY_REQUESTS
        assert response['Retry-After'] == '60'
        assert len(otp_outbox) == 1


class TestLoginVerify:
    def test_returns_tokens(self, api_client, user, otp_outbox):
        request_login(api_client, user.phone_number)

        response = verify(
            api_client,
            'login_verify',
            user.phone_number,
            last_code(otp_outbox),
        )

        assert response.status_code == status.HTTP_200_OK
        assert set(response.data) == {'access', 'refresh'}
        user.refresh_from_db()
        assert user.last_login is not None

    def test_restores_soft_deleted_user(self, api_client, user, otp_outbox):
        user.soft_delete()
        request_login(api_client, user.phone_number)

        response = verify(
            api_client,
            'login_verify',
            user.phone_number,
            last_code(otp_outbox),
        )

        assert response.status_code == status.HTTP_200_OK
        user.refresh_from_db()
        assert not user.is_deleted

    def test_rejects_wrong_code(self, api_client, user, otp_outbox):
        request_login(api_client, user.phone_number)

        response = verify(
            api_client,
            'login_verify',
            user.phone_number,
            wrong_code(last_code(otp_outbox)),
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'Invalid or expired code' in str(response.data['otp'])

    def test_rejects_code_sent_to_another_number(
        self, api_client, user, otp_outbox
    ):
        other_user = UserFactory()
        request_login(api_client, user.phone_number)

        response = verify(
            api_client,
            'login_verify',
            other_user.phone_number,
            last_code(otp_outbox),
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'Invalid or expired code' in str(response.data['otp'])


class TestTokens:
    def login(self, api_client, user, otp_outbox):
        request_login(api_client, user.phone_number)
        response = verify(
            api_client,
            'login_verify',
            user.phone_number,
            last_code(otp_outbox),
        )
        return response.data

    def test_refresh_rotates_and_blacklists_old_token(
        self, api_client, user, otp_outbox
    ):
        tokens = self.login(api_client, user, otp_outbox)
        url = reverse('token_refresh')

        first = api_client.post(url, {'refresh': tokens['refresh']})
        second = api_client.post(url, {'refresh': tokens['refresh']})

        assert first.status_code == status.HTTP_200_OK
        assert first.data['refresh'] != tokens['refresh']
        assert second.status_code == status.HTTP_401_UNAUTHORIZED

    def test_logout_blacklists_refresh_token(
        self, api_client, user, otp_outbox
    ):
        tokens = self.login(api_client, user, otp_outbox)

        logout = api_client.post(
            reverse('logout'), {'refresh': tokens['refresh']}
        )
        refresh = api_client.post(
            reverse('token_refresh'), {'refresh': tokens['refresh']}
        )

        assert logout.status_code == status.HTTP_200_OK
        assert refresh.status_code == status.HTTP_401_UNAUTHORIZED

    def test_refresh_rejects_invalid_token(self, api_client):
        response = api_client.post(
            reverse('token_refresh'), {'refresh': 'not-a-token'}
        )

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_refresh_requires_token(self, api_client):
        response = api_client.post(reverse('token_refresh'), {})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {'refresh'}

    def test_logout_rejects_invalid_token(self, api_client):
        response = api_client.post(
            reverse('logout'), {'refresh': 'not-a-token'}
        )

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
