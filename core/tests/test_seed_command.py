import pytest
from django.core.files.storage import default_storage
from django.core.management import CommandError, call_command
from django.db.models import F

from cart.models import CartItem
from chat.models import Conversation
from chat.tests.factories import ConversationFactory
from core.management.commands import seed
from core.management.commands.seed import (
    AVATAR_COUNT,
    DEMO_EMAIL,
    PRODUCT_IMAGE_COUNT,
    SEED_EMAIL_SUFFIX,
)
from notifications.models import Notification
from orders.models import Order
from orders.tests.factories import OrderFactory
from products.models import Product, ProductImage
from products.tests.factories import ProductFactory
from reviews.models import Review
from users.models import User
from users.tests.factories import UserFactory
from wishlist.models import WishlistItem

pytestmark = pytest.mark.django_db

SMALL_RUN = {
    'users': 6,
    'products': 20,
    'orders': 8,
    'conversations': 4,
    'no_images': True,
}


@pytest.fixture
def debug(settings):
    settings.DEBUG = True


class FakeDownload:
    def __init__(self, url):
        self.url = url

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False

    def read(self):
        return f'image from {self.url}'.encode()


@pytest.fixture
def downloads(monkeypatch):
    pool = [
        *(
            f'products/seed-{index}.jpg'
            for index in range(PRODUCT_IMAGE_COUNT)
        ),
        *(f'avatars/seed-{index}.png' for index in range(AVATAR_COUNT)),
    ]
    for name in pool:
        default_storage.delete(name)
    requested = []

    def fake_urlopen(url, timeout):
        requested.append(url)
        return FakeDownload(url)

    monkeypatch.setattr(seed, 'urlopen', fake_urlopen)
    return requested


class SeedTest:
    def seed_users(self):
        return User.objects.filter(email__endswith=SEED_EMAIL_SUFFIX)

    def share_records_with_a_seed_seller(self, user):
        seed_seller = self.seed_users().exclude(email=DEMO_EMAIL).first()
        OrderFactory(buyer=user, seller=seed_seller)
        ConversationFactory(
            buyer=user, product=ProductFactory(seller=seed_seller)
        )


class TestSeedGuards(SeedTest):
    def test_refuses_to_run_without_debug(self, settings):
        settings.DEBUG = False

        with pytest.raises(CommandError, match='DEBUG=True'):
            call_command('seed', **SMALL_RUN)

    def test_refuses_to_delete_records_shared_with_real_users(
        self, debug, user
    ):
        call_command('seed', **SMALL_RUN)
        seed_ids = set(self.seed_users().values_list('pk', flat=True))
        self.share_records_with_a_seed_seller(user)

        with pytest.raises(CommandError, match='Run with --force'):
            call_command('seed', **SMALL_RUN)

        assert Order.objects.filter(buyer=user).count() == 1
        assert Conversation.objects.filter(buyer=user).count() == 1
        assert set(self.seed_users().values_list('pk', flat=True)) == seed_ids

    def test_force_deletes_records_shared_with_real_users(self, debug, user):
        call_command('seed', **SMALL_RUN)
        self.share_records_with_a_seed_seller(user)

        call_command('seed', **{**SMALL_RUN, 'force': True})

        assert not Order.objects.filter(buyer=user).exists()
        assert not Conversation.objects.filter(buyer=user).exists()
        assert User.objects.filter(pk=user.pk).exists()

    def test_requires_at_least_two_users(self, debug):
        with pytest.raises(CommandError, match='at least 2'):
            call_command('seed', **{**SMALL_RUN, 'users': 1})

        assert not self.seed_users().exists()

    @pytest.mark.parametrize('option', ['products', 'orders', 'conversations'])
    def test_rejects_negative_counts(self, debug, option):
        with pytest.raises(CommandError, match='cannot be negative'):
            call_command('seed', **{**SMALL_RUN, option: -1})

        assert not self.seed_users().exists()


class TestSeedData(SeedTest):
    def test_creates_consistent_demo_data(self, debug):
        call_command('seed', **SMALL_RUN)

        assert self.seed_users().count() == 6
        assert self.seed_users().filter(username='seed_demo').exists()
        assert (
            Product.objects.filter(seller__in=self.seed_users()).count() == 20
        )
        assert Order.objects.exists()
        assert all(order.payments.exists() for order in Order.objects.all())
        assert all(
            order.status_history.exists() for order in Order.objects.all()
        )
        assert Notification.objects.exists()
        assert Conversation.objects.exists()
        assert WishlistItem.objects.filter(user__in=self.seed_users()).exists()
        assert not WishlistItem.objects.filter(
            user_id=F('product__seller_id')
        ).exists()
        assert all(
            review.order.status == Order.Status.DELIVERED
            for review in Review.objects.select_related('order')
        )
        assert not Product.objects.filter(quantity__lt=0).exists()

    def test_downloads_an_image_pool_into_local_media(self, debug, downloads):
        call_command('seed', **{**SMALL_RUN, 'no_images': False})

        assert len(downloads) == len(set(downloads)) == 42
        assert all(
            default_storage.exists(f'products/seed-{index}.jpg')
            for index in range(PRODUCT_IMAGE_COUNT)
        )
        assert (
            self.seed_users().exclude(avatar='').exclude(avatar=None).count()
            == 6
        )
        images = ProductImage.objects.filter(
            product__seller__in=self.seed_users()
        )
        assert images.exists()
        assert all(
            image.image.name.startswith('products/seed-') for image in images
        )

    def test_reseeding_reuses_the_downloaded_pool(self, debug, downloads):
        call_command('seed', **{**SMALL_RUN, 'no_images': False})
        downloads.clear()

        call_command('seed', **{**SMALL_RUN, 'no_images': False})

        assert downloads == []

    def test_no_images_downloads_nothing(self, debug, downloads):
        call_command('seed', **SMALL_RUN)

        assert downloads == []
        assert not ProductImage.objects.exists()

    def test_each_seed_user_has_exactly_one_address(self, debug):
        call_command('seed', **SMALL_RUN)

        for user in self.seed_users():
            [address] = user.addresses.all()
            assert address.phone_number == user.phone_number
            assert str(user.phone_number).startswith('+1650555')

    def test_zero_counts_create_only_users(self, debug):
        call_command(
            'seed',
            **{**SMALL_RUN, 'products': 0, 'orders': 0, 'conversations': 0},
        )

        assert self.seed_users().count() == SMALL_RUN['users']
        assert not Product.objects.exists()
        assert not Order.objects.exists()
        assert not Conversation.objects.exists()

    def test_same_random_seed_gives_same_data(self, debug):
        call_command('seed', **SMALL_RUN)
        first = sorted(self.seed_users().values_list('username', flat=True))

        call_command('seed', **SMALL_RUN)
        second = sorted(self.seed_users().values_list('username', flat=True))

        assert first == second

    def test_seed_users_are_verified_and_in_the_reserved_domain(self, debug):
        call_command('seed', **SMALL_RUN)

        demo = User.objects.get(email=DEMO_EMAIL)
        assert demo.email_verified_at is not None
        assert all(
            user.email.endswith(SEED_EMAIL_SUFFIX)
            and user.email_verified_at is not None
            for user in self.seed_users()
        )


class TestReseeding(SeedTest):
    def test_running_again_replaces_previous_seed_data(self, debug):
        call_command('seed', **SMALL_RUN)
        first_ids = set(self.seed_users().values_list('pk', flat=True))

        call_command('seed', **SMALL_RUN)

        assert self.seed_users().count() == 6
        assert first_ids.isdisjoint(
            self.seed_users().values_list('pk', flat=True)
        )
        assert not User.all_objects.filter(pk__in=first_ids).exists()

    def test_leaves_real_users_data_alone(self, debug, user):
        own_product = ProductFactory(seller=user, quantity=3)

        call_command('seed', **SMALL_RUN)
        call_command('seed', **SMALL_RUN)

        own_product.refresh_from_db()
        assert own_product.quantity == 3
        assert not CartItem.objects.filter(product=own_product).exists()
        assert not WishlistItem.objects.filter(product=own_product).exists()
        assert not Notification.objects.filter(recipient=user).exists()
        assert User.objects.filter(pk=user.pk).exists()

    def test_reseeding_drops_real_users_wishlist_items_on_seed_products(
        self, debug, user
    ):
        call_command('seed', **SMALL_RUN)
        seed_product = Product.objects.filter(
            seller__in=self.seed_users()
        ).first()
        WishlistItem.objects.add(user, seed_product)

        call_command('seed', **SMALL_RUN)

        assert not WishlistItem.all_objects.filter(user=user).exists()
        assert User.objects.filter(pk=user.pk).exists()

    def test_real_user_with_a_seed_like_username_survives(self, debug):
        real_user = UserFactory(username='seed_maria')

        call_command('seed', **SMALL_RUN)
        call_command('seed', **SMALL_RUN)

        assert User.objects.filter(pk=real_user.pk).exists()

    def test_seed_usernames_avoid_real_ones(self, debug):
        real_user = UserFactory(username='seed_demo')

        call_command('seed', **SMALL_RUN)

        demo = User.objects.get(email=DEMO_EMAIL)
        assert demo.username == 'seed_demo_1'
        assert User.objects.filter(pk=real_user.pk).exists()
