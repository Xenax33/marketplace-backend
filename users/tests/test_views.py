import pytest
from django.urls import reverse
from rest_framework import status

from users.constants import RESERVED_EMAIL_DOMAIN
from users.models import User
from users.tests.factories import UserFactory
from users.tests.helpers import code_in, wrong_code

pytestmark = pytest.mark.django_db

EMAIL = 'new.user@example.com'
STRONG_PASSWORD = 'Marketplace-2026!'


class AuthAPITest:
    @pytest.fixture(autouse=True)
    def set_up(self, api_client, mailoutbox):
        self.client = api_client
        self.outbox = mailoutbox

    def signup(self, **overrides):
        payload = {
            'email': EMAIL,
            'username': 'newuser',
            'password': STRONG_PASSWORD,
            **overrides,
        }
        return self.client.post(reverse('signup'), payload, format='json')

    def verify(self, url_name, email, code):
        return self.client.post(
            reverse(url_name), {'email': email, 'otp': code}, format='json'
        )

    def request_login(self, email):
        return self.client.post(
            reverse('login'), {'email': email}, format='json'
        )

    def last_code(self):
        return code_in(self.outbox[-1])


class TestSignup(AuthAPITest):
    def test_creates_unverified_user_and_emails_a_code(self):
        response = self.signup()

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data == {'email': EMAIL, 'username': 'newuser'}
        user = User.objects.get(email=EMAIL)
        assert user.email_verified_at is None
        assert user.check_password(STRONG_PASSWORD)
        [message] = self.outbox
        assert message.to == [EMAIL]
        assert message.subject == 'Your Marketplace code'
        assert 'expires in 5 minutes' in message.body

    def test_stores_the_email_lowercased(self):
        response = self.signup(email='New.User@Example.COM')

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data['email'] == EMAIL
        assert self.outbox[0].to == [EMAIL]

    def test_rejects_registered_email(self):
        UserFactory(email=EMAIL)

        response = self.signup()

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'Please log in' in str(response.data['email'])
        assert self.outbox == []

    def test_rejects_registered_email_in_another_case(self):
        UserFactory(email=EMAIL)

        response = self.signup(email=EMAIL.upper())

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'Please log in' in str(response.data['email'])

    def test_rejects_email_of_soft_deleted_account(self):
        UserFactory(email=EMAIL).soft_delete()

        response = self.signup()

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'Please log in' in str(response.data['email'])

    def test_overwrites_unverified_account(self):
        UserFactory(email=EMAIL, unverified=True)

        response = self.signup(username='renamed')

        assert response.status_code == status.HTTP_201_CREATED
        user = User.objects.get(email=EMAIL)
        assert user.username == 'renamed'
        assert user.check_password(STRONG_PASSWORD)
        assert User.all_objects.filter(email=EMAIL).count() == 1

    def test_never_overwrites_unverified_staff_account(self):
        staff = UserFactory(email=EMAIL, unverified=True, is_staff=True)

        response = self.signup()

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'Please log in' in str(response.data['email'])
        staff.refresh_from_db()
        assert not staff.check_password(STRONG_PASSWORD)

    def test_rejects_unverified_disabled_account(self):
        UserFactory(email=EMAIL, unverified=True, is_active=False)

        response = self.signup()

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'disabled' in str(response.data['email'])

    def test_rejects_taken_username_case_insensitively(self):
        UserFactory(username='TakenName')

        response = self.signup(username='takenname')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'already taken' in str(response.data['username'])

    def test_rejects_username_of_soft_deleted_account(self):
        UserFactory(username='ghost').soft_delete()

        response = self.signup(username='ghost')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'already taken' in str(response.data['username'])

    @pytest.mark.parametrize('username', ['me', 'ME'])
    def test_rejects_reserved_username(self, username):
        response = self.signup(username=username)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.data == {'username': ['This username is reserved.']}
        assert not User.all_objects.exists()

    def test_rejects_weak_password(self):
        response = self.signup(password='12345678')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'password' in response.data

    @pytest.mark.parametrize(
        'email',
        [
            f'demo@{RESERVED_EMAIL_DOMAIN}',
            f'Someone@{RESERVED_EMAIL_DOMAIN.upper()}',
        ],
    )
    def test_rejects_the_reserved_demo_email_domain(self, email):
        response = self.signup(email=email)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'reserved' in str(response.data['email'])
        assert not User.all_objects.filter(username='newuser').exists()

    def test_accepts_a_lookalike_domain(self):
        response = self.signup(
            email=f'demo@not{RESERVED_EMAIL_DOMAIN}',
            password='Sunrise-Harbor-77!',
        )

        assert response.status_code == status.HTTP_201_CREATED

    @pytest.mark.parametrize(
        'email',
        [
            'not-an-email',
            'new.user@',
            '@example.com',
            'new user@example.com',
            'new.user@example',
            '<script>@example.com',
        ],
    )
    def test_rejects_malformed_email(self, email):
        response = self.signup(email=email)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {'email'}
        assert not User.all_objects.exists()
        assert self.outbox == []

    @pytest.mark.parametrize('blank', ['', '   '])
    def test_rejects_blank_email(self, blank):
        response = self.signup(email=blank)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'blank' in str(response.data['email'])

    def test_requires_all_fields(self):
        response = self.client.post(reverse('signup'), {}, format='json')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {'email', 'username', 'password'}

    @pytest.mark.parametrize('username', ['new user', 'new!user', 'a' * 151])
    def test_rejects_invalid_username(self, username):
        response = self.signup(username=username)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {'username'}

    def test_resend_within_cooldown_is_throttled(self):
        self.signup()

        response = self.signup()

        assert response.status_code == status.HTTP_429_TOO_MANY_REQUESTS
        assert len(self.outbox) == 1


class TestSignupVerify(AuthAPITest):
    def test_verifies_email_and_returns_tokens(self):
        self.signup()

        response = self.verify('signup_verify', EMAIL, self.last_code())

        assert response.status_code == status.HTTP_200_OK
        assert set(response.data) == {'access', 'refresh'}
        user = User.objects.get(email=EMAIL)
        assert user.email_verified_at is not None
        assert user.last_login is not None

    def test_accepts_the_email_in_another_case(self):
        self.signup()

        response = self.verify(
            'signup_verify', EMAIL.upper(), self.last_code()
        )

        assert response.status_code == status.HTTP_200_OK

    def test_rejects_wrong_code(self):
        self.signup()

        response = self.verify(
            'signup_verify', EMAIL, wrong_code(self.last_code())
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'otp' in response.data

    def test_rejects_non_digit_code(self):
        response = self.verify('signup_verify', EMAIL, 'abcdef')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'otp' in response.data

    @pytest.mark.parametrize('code', ['12345', '1234567', ''])
    def test_rejects_code_of_wrong_length(self, code):
        response = self.verify('signup_verify', EMAIL, code)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {'otp'}

    def test_rejects_code_without_pending_signup(self):
        response = self.verify('signup_verify', EMAIL, '123456')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'Invalid or expired code' in str(response.data['otp'])


class TestLogin(AuthAPITest):
    def test_emails_a_code_to_a_verified_user(self, user):
        response = self.request_login(user.email)

        assert response.status_code == status.HTTP_200_OK
        assert response.data == {'detail': 'Verification code sent.'}
        assert self.outbox[0].to == [user.email]

    def test_accepts_the_email_in_another_case(self, user):
        response = self.request_login(user.email.upper())

        assert response.status_code == status.HTTP_200_OK
        assert self.outbox[0].to == [user.email]

    def test_rejects_unknown_email(self):
        response = self.request_login(EMAIL)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'Please sign up' in str(response.data['email'])

    def test_rejects_unverified_user(self):
        user = UserFactory(unverified=True)

        response = self.request_login(user.email)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'Please sign up' in str(response.data['email'])

    def test_rejects_disabled_user(self):
        user = UserFactory(is_active=False)

        response = self.request_login(user.email)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'disabled' in str(response.data['email'])

    @pytest.mark.parametrize('email', ['not-an-email', '', '@example.com'])
    def test_rejects_malformed_email(self, email):
        response = self.request_login(email)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {'email'}
        assert self.outbox == []

    def test_resend_within_cooldown_is_throttled(self, user):
        self.request_login(user.email)

        response = self.request_login(user.email)

        assert response.status_code == status.HTTP_429_TOO_MANY_REQUESTS
        assert response['Retry-After'] == '60'
        assert len(self.outbox) == 1


class TestLoginVerify(AuthAPITest):
    def test_returns_tokens(self, user):
        self.request_login(user.email)

        response = self.verify('login_verify', user.email, self.last_code())

        assert response.status_code == status.HTTP_200_OK
        assert set(response.data) == {'access', 'refresh'}
        user.refresh_from_db()
        assert user.last_login is not None

    def test_restores_soft_deleted_user(self, user):
        user.soft_delete()
        self.request_login(user.email)

        response = self.verify('login_verify', user.email, self.last_code())

        assert response.status_code == status.HTTP_200_OK
        user.refresh_from_db()
        assert not user.is_deleted

    def test_rejects_wrong_code(self, user):
        self.request_login(user.email)

        response = self.verify(
            'login_verify', user.email, wrong_code(self.last_code())
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'Invalid or expired code' in str(response.data['otp'])

    def test_rejects_code_sent_to_another_email(self, user):
        other_user = UserFactory()
        self.request_login(user.email)

        response = self.verify(
            'login_verify', other_user.email, self.last_code()
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'Invalid or expired code' in str(response.data['otp'])


class TestTokens(AuthAPITest):
    def login(self, user):
        self.request_login(user.email)
        return self.verify('login_verify', user.email, self.last_code()).data

    def test_refresh_rotates_and_blacklists_old_token(self, user):
        tokens = self.login(user)
        url = reverse('token_refresh')

        first = self.client.post(url, {'refresh': tokens['refresh']})
        second = self.client.post(url, {'refresh': tokens['refresh']})

        assert first.status_code == status.HTTP_200_OK
        assert first.data['refresh'] != tokens['refresh']
        assert second.status_code == status.HTTP_401_UNAUTHORIZED

    def test_logout_blacklists_refresh_token(self, user):
        tokens = self.login(user)

        logout = self.client.post(
            reverse('logout'), {'refresh': tokens['refresh']}
        )
        refresh = self.client.post(
            reverse('token_refresh'), {'refresh': tokens['refresh']}
        )

        assert logout.status_code == status.HTTP_200_OK
        assert refresh.status_code == status.HTTP_401_UNAUTHORIZED

    def test_refresh_rejects_invalid_token(self):
        response = self.client.post(
            reverse('token_refresh'), {'refresh': 'not-a-token'}
        )

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_refresh_requires_token(self):
        response = self.client.post(reverse('token_refresh'), {})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {'refresh'}

    def test_logout_rejects_invalid_token(self):
        response = self.client.post(
            reverse('logout'), {'refresh': 'not-a-token'}
        )

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
