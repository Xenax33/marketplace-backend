import pytest
from django.core.exceptions import ValidationError
from django.db import OperationalError

from reviews.tests.factories import ReviewFactory
from users.models import Address, User
from users.tests.factories import AddressFactory, UserFactory

pytestmark = pytest.mark.django_db

ADDRESS_FIELDS = {
    'full_name': 'Saad Akbar',
    'phone_number': '+923001234567',
    'line1': '12 Mall Road',
    'city': 'Lahore',
    'country': 'PK',
}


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
        assert user.email_verified_at is not None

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
            email='newbie@example.com', username='newbie', password='pass-1'
        )

        assert user.pk is not None
        assert user.email_verified_at is None
        assert user.check_password('pass-1')
        assert not user.is_staff

    def test_overwrites_existing_unverified_account(self):
        existing = UserFactory(email_verified_at=None, username='old')

        user = User.objects.register(
            email=existing.email.upper(),
            username='renamed',
            password='pass-2',
        )

        assert user.pk == existing.pk
        user.refresh_from_db()
        assert user.username == 'renamed'
        assert user.check_password('pass-2')
        assert User.all_objects.count() == 1

    def test_turns_a_username_collision_into_a_validation_error(self):
        UserFactory(username='taken')

        with pytest.raises(ValidationError, match='just registered'):
            User.objects.register(
                email='late@example.com',
                username='taken',
                password='Marketplace-2026!',
            )

        assert not User.all_objects.filter(email='late@example.com').exists()

    def test_restores_a_soft_deleted_unverified_account(self):
        existing = UserFactory(email_verified_at=None)
        existing.soft_delete()

        user = User.objects.register(
            email=existing.email.upper(),
            username='back',
            password='pass-3',
        )

        user.refresh_from_db()
        assert not user.is_deleted


class TestAddressCreateForUser:
    def test_creates_the_users_address(self, user):
        address = Address.objects.create_for_user(user, **ADDRESS_FIELDS)

        assert address.user == user
        assert Address.objects.get() == address

    def test_rejects_a_second_address(self, user):
        AddressFactory(user=user)

        with pytest.raises(
            ValidationError, match='You already have an address.'
        ):
            Address.objects.create_for_user(user, **ADDRESS_FIELDS)

        assert Address.objects.count() == 1

    def test_soft_deleted_address_does_not_count(self, user):
        AddressFactory(user=user).soft_delete()

        Address.objects.create_for_user(user, **ADDRESS_FIELDS)

        assert Address.objects.filter(user=user).count() == 1

    def test_failed_insert_rolls_back_and_releases_the_lock(
        self, user, monkeypatch
    ):
        def failing_create(**fields):
            raise OperationalError('connection lost')

        with monkeypatch.context() as patch:
            patch.setattr(Address.objects, 'create', failing_create)
            with pytest.raises(OperationalError, match='connection lost'):
                Address.objects.create_for_user(user, **ADDRESS_FIELDS)

        assert not Address.objects.exists()
        Address.objects.create_for_user(user, **ADDRESS_FIELDS)
        assert Address.objects.count() == 1


class TestWithRating:
    def rated(self, seller):
        return User.objects.with_rating().get(pk=seller.pk)

    def test_averages_and_counts_reviews_of_the_sellers_orders(self):
        seller = UserFactory()
        for rating in (5, 4, 4):
            ReviewFactory(order__seller=seller, rating=rating)

        user = self.rated(seller)

        assert user.rating_count == 3
        assert user.rating_average == pytest.approx(13 / 3)

    def test_seller_without_reviews_has_no_average(self):
        user = self.rated(UserFactory())

        assert user.rating_count == 0
        assert user.rating_average is None

    def test_ignores_soft_deleted_reviews_and_orders(self):
        seller = UserFactory()
        ReviewFactory(order__seller=seller, rating=5)
        ReviewFactory(order__seller=seller, rating=1).soft_delete()
        ReviewFactory(order__seller=seller, rating=1).order.soft_delete()

        user = self.rated(seller)

        assert user.rating_count == 1
        assert user.rating_average == 5

    def test_reviews_given_as_a_buyer_do_not_count(self):
        buyer = UserFactory()
        ReviewFactory(order__buyer=buyer, rating=1)

        assert self.rated(buyer).rating_count == 0
