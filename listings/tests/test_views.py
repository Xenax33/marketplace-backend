from decimal import Decimal

import pytest
from django.urls import reverse
from rest_framework import status

from core.tests.fakes import FAKE_PUBLIC_ID
from listings.models import Listing, ListingImage
from listings.serializers import MAX_LISTING_IMAGES
from listings.tests.factories import (
    CategoryFactory,
    ListingFactory,
    ListingImageFactory,
)
from users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db

HIDDEN = Listing.Status.HIDDEN
SOLD_OUT = Listing.Status.SOLD_OUT
LISTING_LIST_URL = reverse('listing_list')
MY_LISTINGS_URL = reverse('my_listing_list_create')
CREATE_PAYLOAD = {
    'title': 'iPhone 15 Pro, 256 GB',
    'description': 'Barely used, comes with the original box.',
    'price': '899.00',
    'quantity': 1,
    'condition': 'used',
    'city': 'Lahore',
    'category': 'mobile-phones',
}


def listing_url(listing):
    return reverse('listing_detail', args=[listing.pk])


def my_listing_url(listing):
    return reverse('my_listing_detail', args=[listing.pk])


def images_url(listing):
    return reverse('my_listing_image_create', args=[listing.pk])


def image_url(image):
    return reverse(
        'my_listing_image_detail', args=[image.listing_id, image.pk]
    )


def result_ids(response):
    return [listing['id'] for listing in response.data['results']]


class TestCategoryList:
    def test_lists_categories_by_name_without_pagination(self, api_client):
        response = api_client.get(reverse('category_list'))

        assert response.status_code == status.HTTP_200_OK
        names = [category['name'] for category in response.data]
        assert names == sorted(names)
        assert {'name': 'Books', 'slug': 'books'} in response.data

    def test_excludes_deleted_categories(self, api_client):
        CategoryFactory(name='Retired', slug='retired').soft_delete()

        response = api_client.get(reverse('category_list'))

        assert 'retired' not in [
            category['slug'] for category in response.data
        ]


class TestListingBrowse:
    def test_shows_only_active_listings_of_visible_sellers(self, api_client):
        active = ListingFactory()
        ListingFactory(status=HIDDEN)
        ListingFactory(quantity=0)
        ListingFactory().soft_delete()
        ListingFactory(seller=UserFactory(is_active=False))
        deleted_seller = UserFactory()
        ListingFactory(seller=deleted_seller)
        deleted_seller.soft_delete()

        response = api_client.get(LISTING_LIST_URL)

        assert response.status_code == status.HTTP_200_OK
        assert result_ids(response) == [active.pk]

    def test_orders_newest_first(self, api_client):
        older = ListingFactory()
        newer = ListingFactory()

        response = api_client.get(LISTING_LIST_URL)

        assert result_ids(response) == [newer.pk, older.pk]

    def test_card_has_seller_category_and_cover_image(self, api_client):
        listing = ListingFactory()
        ListingImageFactory(listing=listing, position=1)
        cover = ListingImageFactory(listing=listing, position=0)

        response = api_client.get(LISTING_LIST_URL)

        cover.refresh_from_db()
        card = response.data['results'][0]
        assert card['seller']['username'] == listing.seller.username
        assert card['category'] == listing.category.slug
        assert card['cover_image'] == cover.image.url
        assert 'description' not in card

    def test_card_without_images_has_no_cover(self, api_client):
        ListingFactory()

        response = api_client.get(LISTING_LIST_URL)

        assert response.data['results'][0]['cover_image'] is None

    def test_query_count_does_not_grow_with_listings(
        self, api_client, django_assert_num_queries
    ):
        for _ in range(5):
            ListingImageFactory.create_batch(2, listing=ListingFactory())

        with django_assert_num_queries(3):
            api_client.get(LISTING_LIST_URL)


class TestListingDetail:
    def test_shows_full_listing_with_ordered_images(self, api_client):
        listing = ListingFactory()
        second = ListingImageFactory(listing=listing, position=1)
        first = ListingImageFactory(listing=listing, position=0)

        response = api_client.get(listing_url(listing))

        assert response.status_code == status.HTTP_200_OK
        assert response.data['description'] == listing.description
        assert [image['id'] for image in response.data['images']] == [
            first.pk,
            second.pk,
        ]
        assert 'phone_number' not in response.data['seller']

    def test_sold_out_listing_is_viewable(self, api_client):
        listing = ListingFactory(quantity=0)

        response = api_client.get(listing_url(listing))

        assert response.status_code == status.HTTP_200_OK
        assert response.data['status'] == SOLD_OUT

    def test_hidden_listing_returns_404(self, api_client):
        listing = ListingFactory(status=HIDDEN)

        response = api_client.get(listing_url(listing))

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_listing_of_deleted_seller_returns_404(self, api_client):
        listing = ListingFactory()
        listing.seller.soft_delete()

        response = api_client.get(listing_url(listing))

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_deleted_listing_returns_404(self, api_client):
        listing = ListingFactory()
        listing.soft_delete()

        response = api_client.get(listing_url(listing))

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_listing_of_disabled_seller_returns_404(self, api_client):
        listing = ListingFactory(seller=UserFactory(is_active=False))

        response = api_client.get(listing_url(listing))

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_unknown_listing_returns_404(self, api_client):
        response = api_client.get(reverse('listing_detail', args=[999999]))

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_uses_two_queries(self, api_client, django_assert_num_queries):
        listing = ListingFactory()
        ListingImageFactory.create_batch(3, listing=listing)

        with django_assert_num_queries(2):
            api_client.get(listing_url(listing))


class TestMyListings:
    def test_lists_all_own_listings_including_hidden(self, auth_client, user):
        visible = ListingFactory(seller=user)
        hidden = ListingFactory(seller=user, status=HIDDEN)
        sold_out = ListingFactory(seller=user, quantity=0)
        ListingFactory()

        response = auth_client.get(MY_LISTINGS_URL)

        assert result_ids(response) == [sold_out.pk, hidden.pk, visible.pk]

    def test_query_count_does_not_grow_with_listings(
        self, auth_client, user, django_assert_num_queries
    ):
        for _ in range(5):
            ListingImageFactory(listing=ListingFactory(seller=user))

        with django_assert_num_queries(3):
            auth_client.get(MY_LISTINGS_URL)

    def test_requires_authentication(self, api_client):
        response = api_client.get(MY_LISTINGS_URL)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED


class TestMyListingCreate:
    def test_creates_active_listing_for_current_user(self, auth_client, user):
        response = auth_client.post(MY_LISTINGS_URL, CREATE_PAYLOAD)

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data['status'] == Listing.Status.ACTIVE
        assert response.data['category'] == 'mobile-phones'
        assert response.data['images'] == []
        listing = Listing.objects.get(pk=response.data['id'])
        assert listing.seller == user
        assert listing.price == Decimal('899.00')

    @pytest.mark.parametrize(
        ('field', 'value', 'message'),
        [
            ('price', '0', 'greater than 0'),
            ('price', '-5.00', 'greater than 0'),
            ('price', 'abc', 'valid number'),
            ('price', '1.234', 'decimal places'),
            ('price', '100000000.00', 'digits in total'),
            ('quantity', 0, 'at least 1'),
            ('quantity', -1, 'greater than or equal to 0'),
            ('quantity', 'abc', 'valid integer'),
            ('title', 'a' * 121, 'no more than 120'),
            ('title', '', 'may not be blank'),
            ('condition', 'broken', 'not a valid choice'),
            ('category', 'no-such-category', 'does not exist'),
            ('status', 'sold_out', 'not a valid choice'),
        ],
    )
    def test_rejects_invalid_values(self, auth_client, field, value, message):
        response = auth_client.post(
            MY_LISTINGS_URL, {**CREATE_PAYLOAD, field: value}
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert message in str(response.data[field])

    def test_rejects_deleted_category(self, auth_client):
        CategoryFactory(slug='retired').soft_delete()

        response = auth_client.post(
            MY_LISTINGS_URL, {**CREATE_PAYLOAD, 'category': 'retired'}
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_requires_mandatory_fields(self, auth_client):
        response = auth_client.post(MY_LISTINGS_URL, {})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {
            'title',
            'description',
            'price',
            'condition',
            'city',
            'category',
        }

    def test_requires_authentication(self, api_client):
        response = api_client.post(MY_LISTINGS_URL, CREATE_PAYLOAD)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert not Listing.objects.exists()

    def test_accepts_boundary_values(self, auth_client):
        response = auth_client.post(
            MY_LISTINGS_URL,
            {**CREATE_PAYLOAD, 'title': 'a' * 120, 'price': '0.01'},
        )

        assert response.status_code == status.HTTP_201_CREATED

    def test_can_create_hidden_listing(self, auth_client):
        response = auth_client.post(
            MY_LISTINGS_URL, {**CREATE_PAYLOAD, 'status': HIDDEN}
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data['status'] == HIDDEN


class TestMyListingUpdate:
    def test_hides_and_unhides_listing(self, auth_client, user):
        listing = ListingFactory(seller=user)

        hidden = auth_client.patch(my_listing_url(listing), {'status': HIDDEN})
        shown = auth_client.patch(
            my_listing_url(listing), {'status': 'active'}
        )

        assert hidden.data['status'] == HIDDEN
        assert shown.data['status'] == Listing.Status.ACTIVE

    def test_setting_quantity_to_zero_marks_sold_out(self, auth_client, user):
        listing = ListingFactory(seller=user)

        response = auth_client.patch(my_listing_url(listing), {'quantity': 0})

        assert response.data['status'] == SOLD_OUT

    def test_rejects_setting_sold_out_directly(self, auth_client, user):
        listing = ListingFactory(seller=user)

        response = auth_client.patch(
            my_listing_url(listing), {'status': SOLD_OUT}
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        listing.refresh_from_db()
        assert listing.status == Listing.Status.ACTIVE

    def test_restocking_sold_out_listing_reactivates_it(
        self, auth_client, user
    ):
        listing = ListingFactory(seller=user, quantity=0)

        response = auth_client.patch(my_listing_url(listing), {'quantity': 3})

        assert response.data['status'] == Listing.Status.ACTIVE

    def test_patch_changes_only_sent_fields(self, auth_client, user):
        listing = ListingFactory(seller=user, title='Old title', city='Lahore')

        response = auth_client.patch(
            my_listing_url(listing), {'title': 'New title'}
        )

        assert response.status_code == status.HTTP_200_OK
        listing.refresh_from_db()
        assert listing.title == 'New title'
        assert listing.city == 'Lahore'

    def test_other_users_listing_returns_404(self, auth_client):
        listing = ListingFactory()

        responses = [
            auth_client.get(my_listing_url(listing)),
            auth_client.patch(my_listing_url(listing), {'title': 'Mine now'}),
            auth_client.delete(my_listing_url(listing)),
        ]

        assert all(
            response.status_code == status.HTTP_404_NOT_FOUND
            for response in responses
        )
        listing.refresh_from_db()
        assert listing.title != 'Mine now'
        assert not listing.is_deleted

    def test_put_is_not_allowed(self, auth_client, user):
        listing = ListingFactory(seller=user)

        response = auth_client.put(my_listing_url(listing), CREATE_PAYLOAD)

        assert response.status_code == status.HTTP_405_METHOD_NOT_ALLOWED

    def test_delete_soft_deletes_listing_and_images(self, auth_client, user):
        image = ListingImageFactory(listing=ListingFactory(seller=user))

        response = auth_client.delete(my_listing_url(image.listing))

        assert response.status_code == status.HTTP_204_NO_CONTENT
        image.refresh_from_db()
        assert image.listing.is_deleted
        assert image.is_deleted


class TestMyListingImages:
    def test_uploads_append_in_order(
        self, auth_client, user, make_image, fake_cloudinary_upload
    ):
        listing = ListingFactory(seller=user)

        first = auth_client.post(
            images_url(listing), {'image': make_image()}, format='multipart'
        )
        second = auth_client.post(
            images_url(listing), {'image': make_image()}, format='multipart'
        )

        assert first.status_code == status.HTTP_201_CREATED
        assert (first.data['position'], second.data['position']) == (0, 1)
        assert FAKE_PUBLIC_ID in first.data['image']
        assert fake_cloudinary_upload[0]['folder'] == 'listings'

    def test_rejects_more_than_max_images(self, auth_client, user, make_image):
        listing = ListingFactory(seller=user)
        ListingImageFactory.create_batch(MAX_LISTING_IMAGES, listing=listing)

        response = auth_client.post(
            images_url(listing), {'image': make_image()}, format='multipart'
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'at most 5 images' in str(response.data['image'])

    def test_deleted_images_free_up_slots(self, auth_client, user, make_image):
        listing = ListingFactory(seller=user)
        images = ListingImageFactory.create_batch(
            MAX_LISTING_IMAGES, listing=listing
        )
        images[0].delete()

        response = auth_client.post(
            images_url(listing), {'image': make_image()}, format='multipart'
        )

        assert response.status_code == status.HTTP_201_CREATED

    def test_rejects_unsupported_format(self, auth_client, user, make_image):
        listing = ListingFactory(seller=user)

        response = auth_client.post(
            images_url(listing),
            {'image': make_image('GIF', 'image.gif')},
            format='multipart',
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_cannot_upload_to_other_users_listing(
        self, auth_client, make_image
    ):
        listing = ListingFactory()

        response = auth_client.post(
            images_url(listing), {'image': make_image()}, format='multipart'
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert not ListingImage.objects.filter(listing=listing).exists()

    def test_reorders_image(self, auth_client, user):
        image = ListingImageFactory(listing=ListingFactory(seller=user))

        response = auth_client.patch(image_url(image), {'position': 4})

        assert response.status_code == status.HTTP_200_OK
        image.refresh_from_db()
        assert image.position == 4

    def test_deletes_image(self, auth_client, user):
        image = ListingImageFactory(listing=ListingFactory(seller=user))

        response = auth_client.delete(image_url(image))

        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert ListingImage.all_objects.get(pk=image.pk).is_deleted

    def test_other_users_image_returns_404(self, auth_client):
        image = ListingImageFactory()

        response = auth_client.delete(image_url(image))

        assert response.status_code == status.HTTP_404_NOT_FOUND
        image.refresh_from_db()
        assert not image.is_deleted

    def test_rejects_oversized_image(
        self, auth_client, user, make_image, monkeypatch
    ):
        monkeypatch.setattr('core.validators.MAX_IMAGE_SIZE_MB', 0)
        listing = ListingFactory(seller=user)

        response = auth_client.post(
            images_url(listing), {'image': make_image()}, format='multipart'
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not ListingImage.objects.filter(listing=listing).exists()

    def test_rejects_missing_image(self, auth_client, user):
        listing = ListingFactory(seller=user)

        response = auth_client.post(
            images_url(listing), {}, format='multipart'
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {'image'}

    def test_rejects_negative_position(self, auth_client, user):
        image = ListingImageFactory(listing=ListingFactory(seller=user))

        response = auth_client.patch(image_url(image), {'position': -1})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        image.refresh_from_db()
        assert image.position != -1

    def test_upload_requires_authentication(self, api_client, make_image):
        listing = ListingFactory()

        response = api_client.post(
            images_url(listing), {'image': make_image()}, format='multipart'
        )

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
