import pytest
from django.core.management import CommandError, call_command

from cart.models import CartItem
from chat.models import Conversation
from listings.models import Listing, ListingImage
from listings.tests.factories import ListingFactory
from notifications.models import Notification
from orders.models import Order
from reviews.models import Review
from users.models import User

pytestmark = pytest.mark.django_db

SMALL_RUN = {
    'users': 6,
    'listings': 20,
    'orders': 8,
    'conversations': 4,
    'no_images': True,
}


@pytest.fixture
def debug(settings):
    settings.DEBUG = True


def seed_users():
    return User.objects.filter(username__startswith='seed_')


def test_refuses_to_run_without_debug(settings):
    settings.DEBUG = False

    with pytest.raises(CommandError, match='DEBUG=True'):
        call_command('seed', **SMALL_RUN)


def test_creates_consistent_demo_data(debug):
    call_command('seed', **SMALL_RUN)

    assert seed_users().count() == 6
    assert seed_users().filter(username='seed_demo').exists()
    assert Listing.objects.filter(seller__in=seed_users()).count() == 20
    assert Order.objects.exists()
    assert all(order.payments.exists() for order in Order.objects.all())
    assert all(order.status_history.exists() for order in Order.objects.all())
    assert Notification.objects.exists()
    assert Conversation.objects.exists()
    assert all(
        review.order.status == Order.Status.DELIVERED
        for review in Review.objects.select_related('order')
    )
    assert not Listing.objects.filter(quantity__lt=0).exists()


def test_running_again_replaces_previous_seed_data(debug):
    call_command('seed', **SMALL_RUN)
    first_ids = set(seed_users().values_list('pk', flat=True))

    call_command('seed', **SMALL_RUN)

    assert seed_users().count() == 6
    assert first_ids.isdisjoint(seed_users().values_list('pk', flat=True))
    assert not User.all_objects.filter(pk__in=first_ids).exists()


def test_leaves_real_users_data_alone(debug, user):
    own_listing = ListingFactory(seller=user, quantity=3)

    call_command('seed', **SMALL_RUN)
    call_command('seed', **SMALL_RUN)

    own_listing.refresh_from_db()
    assert own_listing.quantity == 3
    assert not CartItem.objects.filter(listing=own_listing).exists()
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
    assert ListingImage.objects.filter(
        listing__seller__in=seed_users()
    ).exists()
