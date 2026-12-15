import pytest

from users.models import User
from users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


class TestCreateUser:
    def test_hashes_password(self):
        user = User.objects.create_user(
            email='bob@example.com',
            username='bob',
            password='secret-pass-123',
        )

        assert user.password != 'secret-pass-123'
        assert user.check_password('secret-pass-123')
        assert not user.is_staff
        assert not user.is_superuser

    @pytest.mark.parametrize(
        'raw', ['Carol@Example.com', 'CAROL@EXAMPLE.COM', 'carol@example.com']
    )
    def test_stores_the_email_lowercased(self, raw):
        user = User.objects.create_user(
            email=raw, username='carol', password='secret-pass-123'
        )

        user.refresh_from_db()
        assert user.email == 'carol@example.com'


class TestCreateSuperuser:
    def test_sets_admin_flags(self):
        user = User.objects.create_superuser(
            email='admin@example.com',
            username='admin',
            password='secret-pass-123',
        )

        assert user.is_staff
        assert user.is_superuser
        assert user.phone_verified_at is not None

    def test_rejects_non_staff(self):
        with pytest.raises(ValueError, match='is_staff=True'):
            User.objects.create_superuser(
                email='admin@example.com',
                username='admin',
                password='secret-pass-123',
                is_staff=False,
            )

    def test_rejects_non_superuser(self):
        with pytest.raises(ValueError, match='is_superuser=True'):
            User.objects.create_superuser(
                email='admin@example.com',
                username='admin',
                password='secret-pass-123',
                is_superuser=False,
            )


class TestGetByNaturalKey:
    def test_finds_the_user_by_email(self, user):
        assert User.objects.get_by_natural_key(user.email) == user

    def test_email_case_does_not_matter(self, user):
        assert User.objects.get_by_natural_key(user.email.upper()) == user

    def test_soft_deleted_user_cannot_be_found_for_login(self, user):
        user.soft_delete()

        with pytest.raises(User.DoesNotExist):
            User.objects.get_by_natural_key(user.email)


class TestRegister:
    def test_creates_unverified_user_with_hashed_password(self):
        user = User.objects.register(
            phone_number='+14155550111', username='newbie', password='pass-1'
        )

        assert user.pk is not None
        assert user.phone_verified_at is None
        assert user.check_password('pass-1')
        assert not user.is_staff

    def test_overwrites_existing_unverified_account(self):
        existing = UserFactory(phone_verified_at=None, username='old')

        user = User.objects.register(
            phone_number=existing.phone_number,
            username='renamed',
            password='pass-2',
        )

        assert user.pk == existing.pk
        user.refresh_from_db()
        assert user.username == 'renamed'
        assert user.check_password('pass-2')
        assert User.all_objects.count() == 1

    def test_restores_a_soft_deleted_unverified_account(self):
        existing = UserFactory(phone_verified_at=None)
        existing.soft_delete()

        user = User.objects.register(
            phone_number=existing.phone_number,
            username='back',
            password='pass-3',
        )

        user.refresh_from_db()
        assert not user.is_deleted
