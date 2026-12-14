import pytest
from django.core.management import CommandError, call_command

from cart.models import CartItem
from chat.models import Conversation
from chat.tests.factories import ConversationFactory
from core.management.commands.seed import DEMO_PHONE_NUMBER, SEED_PHONE_PREFIX
from notifications.models import Notification
from orders.models import Order
from orders.tests.factories import OrderFactory
from products.models import Product, ProductImage
from products.tests.factories import ProductFactory
from reviews.models import Review
from users.models import User
from users.tests.factories import UserFactory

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


def seed_users():
    return User.objects.filter(phone_number__startswith=SEED_PHONE_PREFIX)


def test_refuses_to_run_without_debug(settings):
    settings.DEBUG = False

    with pytest.raises(CommandError, match='DEBUG=True'):
        call_command('seed', **SMALL_RUN)


def test_creates_consistent_demo_data(debug):
    call_command('seed', **SMALL_RUN)

    assert seed_users().count() == 6
    assert seed_users().filter(username='seed_demo').exists()
    assert Product.objects.filter(seller__in=seed_users()).count() == 20
    assert Order.objects.exists()
    assert all(order.payments.exists() for order in Order.objects.all())
    assert all(order.status_history.exists() for order in Order.objects.all())
    assert Notification.objects.exists()
    assert Conversation.objects.exists()
    assert all(
        review.order.status == Order.Status.DELIVERED
        for review in Review.objects.select_related('order')
    )
    assert not Product.objects.filter(quantity__lt=0).exists()


def test_running_again_replaces_previous_seed_data(debug):
    call_command('seed', **SMALL_RUN)
    first_ids = set(seed_users().values_list('pk', flat=True))

    call_command('seed', **SMALL_RUN)

    assert seed_users().count() == 6
    assert first_ids.isdisjoint(seed_users().values_list('pk', flat=True))
    assert not User.all_objects.filter(pk__in=first_ids).exists()


def test_leaves_real_users_data_alone(debug, user):
    own_product = ProductFactory(seller=user, quantity=3)

    call_command('seed', **SMALL_RUN)
    call_command('seed', **SMALL_RUN)

    own_product.refresh_from_db()
    assert own_product.quantity == 3
    assert not CartItem.objects.filter(product=own_product).exists()
    assert not Notification.objects.filter(recipient=user).exists()
    assert User.objects.filter(pk=user.pk).exists()


def test_uploads_an_image_pool_once_and_reuses_it(
    debug, fake_cloudinary_upload
):
    call_command('seed', **{**SMALL_RUN, 'no_images': False})

    public_ids = [upload['public_id'] for upload in fake_cloudinary_upload]
    assert len(public_ids) == len(set(public_ids)) == 42
    assert all(
        upload['overwrite'] is False for upload in fake_cloudinary_upload
    )
    assert seed_users().exclude(avatar=None).count() == 6
    assert ProductImage.objects.filter(
        product__seller__in=seed_users()
    ).exists()


def share_records_with_a_seed_seller(user):
    seed_seller = seed_users().exclude(phone_number=DEMO_PHONE_NUMBER).first()
    OrderFactory(buyer=user, seller=seed_seller)
    ConversationFactory(buyer=user, product=ProductFactory(seller=seed_seller))


def test_real_user_with_a_seed_like_username_survives(debug):
    real_user = UserFactory(username='seed_maria')

    call_command('seed', **SMALL_RUN)
    call_command('seed', **SMALL_RUN)

    assert User.objects.filter(pk=real_user.pk).exists()


def test_seed_usernames_avoid_real_ones(debug):
    real_user = UserFactory(username='seed_demo')

    call_command('seed', **SMALL_RUN)

    demo = User.objects.get(phone_number=DEMO_PHONE_NUMBER)
    assert demo.username == 'seed_demo_1'
    assert User.objects.filter(pk=real_user.pk).exists()


def test_refuses_to_delete_records_shared_with_real_users(debug, user):
    call_command('seed', **SMALL_RUN)
    seed_ids = set(seed_users().values_list('pk', flat=True))
    share_records_with_a_seed_seller(user)

    with pytest.raises(CommandError, match='Run with --force'):
        call_command('seed', **SMALL_RUN)

    assert Order.objects.filter(buyer=user).count() == 1
    assert Conversation.objects.filter(buyer=user).count() == 1
    assert set(seed_users().values_list('pk', flat=True)) == seed_ids


def test_force_deletes_records_shared_with_real_users(debug, user):
    call_command('seed', **SMALL_RUN)
    share_records_with_a_seed_seller(user)

    call_command('seed', **{**SMALL_RUN, 'force': True})

    assert not Order.objects.filter(buyer=user).exists()
    assert not Conversation.objects.filter(buyer=user).exists()
    assert User.objects.filter(pk=user.pk).exists()
