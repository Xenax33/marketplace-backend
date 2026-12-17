from decimal import Decimal

import pytest
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework import status

from products.managers import MAX_PRODUCT_IMAGES
from products.models import Product, ProductImage
from products.tests.factories import (
    CategoryFactory,
    ProductFactory,
    ProductImageFactory,
)
from users.tests.factories import UserFactory
from wishlist.tests.factories import WishlistItemFactory

pytestmark = pytest.mark.django_db

HIDDEN = Product.Status.HIDDEN
SOLD_OUT = Product.Status.SOLD_OUT
PRODUCT_LIST_URL = reverse('product_list')
MY_PRODUCTS_URL = reverse('my_product_list_create')
CREATE_PAYLOAD = {
    'title': 'iPhone 15 Pro, 256 GB',
    'description': 'Barely used, comes with the original box.',
    'price': '899.00',
    'quantity': 1,
    'condition': 'used',
    'city': 'Lahore',
    'category': 'mobile-phones',
}


class ProductAPITest:
    def product_url(self, product):
        return reverse('product_detail', args=[product.pk])

    def my_product_url(self, product):
        return reverse('my_product_detail', args=[product.pk])

    def images_url(self, product):
        return reverse('my_product_image_create', args=[product.pk])

    def image_url(self, image):
        return reverse(
            'my_product_image_detail', args=[image.product_id, image.pk]
        )

    def result_ids(self, response):
        return [product['id'] for product in response.data['results']]


class TestCategoryList(ProductAPITest):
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


class TestProductBrowse(ProductAPITest):
    def test_shows_only_active_products_of_visible_sellers(self, api_client):
        active = ProductFactory()
        ProductFactory(status=HIDDEN)
        ProductFactory(quantity=0)
        ProductFactory().soft_delete()
        ProductFactory(seller=UserFactory(is_active=False))
        deleted_seller = UserFactory()
        ProductFactory(seller=deleted_seller)
        deleted_seller.soft_delete()

        response = api_client.get(PRODUCT_LIST_URL)

        assert response.status_code == status.HTTP_200_OK
        assert self.result_ids(response) == [active.pk]

    def test_orders_newest_first(self, api_client):
        older = ProductFactory()
        newer = ProductFactory()

        response = api_client.get(PRODUCT_LIST_URL)

        assert self.result_ids(response) == [newer.pk, older.pk]

    def test_card_has_seller_category_and_cover_image(self, api_client):
        product = ProductFactory()
        ProductImageFactory(product=product, position=1)
        cover = ProductImageFactory(product=product, position=0)

        response = api_client.get(PRODUCT_LIST_URL)

        cover.refresh_from_db()
        card = response.data['results'][0]
        assert card['seller']['username'] == product.seller.username
        assert card['category'] == product.category.slug
        assert card['cover_image'] == (f'http://testserver{cover.image.url}')
        assert 'description' not in card

    def test_card_without_images_has_no_cover(self, api_client):
        ProductFactory()

        response = api_client.get(PRODUCT_LIST_URL)

        assert response.data['results'][0]['cover_image'] is None

    def test_query_count_does_not_grow_with_products(
        self, api_client, django_assert_num_queries
    ):
        for _ in range(5):
            ProductImageFactory.create_batch(2, product=ProductFactory())

        with django_assert_num_queries(3):
            api_client.get(PRODUCT_LIST_URL)


class TestProductDetail(ProductAPITest):
    def test_shows_full_product_with_ordered_images(self, api_client):
        product = ProductFactory()
        second = ProductImageFactory(product=product, position=1)
        first = ProductImageFactory(product=product, position=0)

        response = api_client.get(self.product_url(product))

        assert response.status_code == status.HTTP_200_OK
        assert response.data['description'] == product.description
        assert [image['id'] for image in response.data['images']] == [
            first.pk,
            second.pk,
        ]
        assert 'phone_number' not in response.data['seller']
        assert 'email' not in response.data['seller']

    def test_image_urls_are_absolute(self, api_client):
        product = ProductFactory()
        image = ProductImageFactory(product=product)

        response = api_client.get(self.product_url(product))

        assert response.data['images'][0]['image'] == (
            f'http://testserver{image.image.url}'
        )
        assert response.data['cover_image'] == (
            f'http://testserver{image.image.url}'
        )

    def test_sold_out_product_is_viewable(self, api_client):
        product = ProductFactory(quantity=0)

        response = api_client.get(self.product_url(product))

        assert response.status_code == status.HTTP_200_OK
        assert response.data['status'] == SOLD_OUT

    def test_hidden_product_returns_404(self, api_client):
        product = ProductFactory(status=HIDDEN)

        response = api_client.get(self.product_url(product))

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_product_of_deleted_seller_returns_404(self, api_client):
        product = ProductFactory()
        product.seller.soft_delete()

        response = api_client.get(self.product_url(product))

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_deleted_product_returns_404(self, api_client):
        product = ProductFactory()
        product.soft_delete()

        response = api_client.get(self.product_url(product))

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_product_of_disabled_seller_returns_404(self, api_client):
        product = ProductFactory(seller=UserFactory(is_active=False))

        response = api_client.get(self.product_url(product))

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_unknown_product_returns_404(self, api_client):
        response = api_client.get(reverse('product_detail', args=[999999]))

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_uses_two_queries(self, api_client, django_assert_num_queries):
        product = ProductFactory()
        ProductImageFactory.create_batch(3, product=product)

        with django_assert_num_queries(2):
            api_client.get(self.product_url(product))


class TestIsWishlisted(ProductAPITest):
    def test_list_marks_only_my_wishlisted_products(self, auth_client, user):
        saved = ProductFactory()
        saved_by_someone_else = ProductFactory()
        WishlistItemFactory(user=user, product=saved)
        WishlistItemFactory(product=saved_by_someone_else)

        response = auth_client.get(PRODUCT_LIST_URL)

        flags = {
            product['id']: product['is_wishlisted']
            for product in response.data['results']
        }
        assert flags == {saved.pk: True, saved_by_someone_else.pk: False}

    def test_detail_shows_whether_i_saved_it(self, auth_client, user):
        saved = ProductFactory()
        WishlistItemFactory(user=user, product=saved)

        saved_response = auth_client.get(self.product_url(saved))
        other_response = auth_client.get(self.product_url(ProductFactory()))

        assert saved_response.data['is_wishlisted'] is True
        assert other_response.data['is_wishlisted'] is False

    def test_removed_item_is_not_wishlisted(self, auth_client, user):
        item = WishlistItemFactory(user=user)
        item.delete()

        response = auth_client.get(self.product_url(item.product))

        assert response.data['is_wishlisted'] is False

    def test_logged_out_users_see_false(self, api_client):
        product = ProductFactory()
        WishlistItemFactory(product=product)

        list_response = api_client.get(PRODUCT_LIST_URL)
        detail_response = api_client.get(self.product_url(product))

        assert list_response.data['results'][0]['is_wishlisted'] is False
        assert detail_response.data['is_wishlisted'] is False

    def test_adds_no_queries_when_logged_in(
        self, auth_client, user, django_assert_num_queries
    ):
        for _ in range(5):
            product = ProductFactory()
            ProductImageFactory(product=product)
            WishlistItemFactory(user=user, product=product)

        with django_assert_num_queries(3):
            auth_client.get(PRODUCT_LIST_URL)
        with django_assert_num_queries(2):
            auth_client.get(self.product_url(product))


class TestMyProducts(ProductAPITest):
    def test_lists_all_own_products_including_hidden(self, auth_client, user):
        visible = ProductFactory(seller=user)
        hidden = ProductFactory(seller=user, status=HIDDEN)
        sold_out = ProductFactory(seller=user, quantity=0)
        ProductFactory()

        response = auth_client.get(MY_PRODUCTS_URL)

        assert self.result_ids(response) == [
            sold_out.pk,
            hidden.pk,
            visible.pk,
        ]

    def test_query_count_does_not_grow_with_products(
        self, auth_client, user, django_assert_num_queries
    ):
        for _ in range(5):
            ProductImageFactory(product=ProductFactory(seller=user))

        with django_assert_num_queries(3):
            auth_client.get(MY_PRODUCTS_URL)

    def test_requires_authentication(self, api_client):
        response = api_client.get(MY_PRODUCTS_URL)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED


class TestMyProductCreate(ProductAPITest):
    def test_creates_active_product_for_current_user(self, auth_client, user):
        response = auth_client.post(MY_PRODUCTS_URL, CREATE_PAYLOAD)

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data['status'] == Product.Status.ACTIVE
        assert response.data['category'] == 'mobile-phones'
        assert response.data['images'] == []
        product = Product.objects.get(pk=response.data['id'])
        assert product.seller == user
        assert product.price == Decimal('899.00')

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
            MY_PRODUCTS_URL, {**CREATE_PAYLOAD, field: value}
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert message in str(response.data[field])

    def test_rejects_deleted_category(self, auth_client):
        CategoryFactory(slug='retired').soft_delete()

        response = auth_client.post(
            MY_PRODUCTS_URL, {**CREATE_PAYLOAD, 'category': 'retired'}
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_requires_mandatory_fields(self, auth_client):
        response = auth_client.post(MY_PRODUCTS_URL, {})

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
        response = api_client.post(MY_PRODUCTS_URL, CREATE_PAYLOAD)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert not Product.objects.exists()

    def test_accepts_boundary_values(self, auth_client):
        response = auth_client.post(
            MY_PRODUCTS_URL,
            {**CREATE_PAYLOAD, 'title': 'a' * 120, 'price': '0.01'},
        )

        assert response.status_code == status.HTTP_201_CREATED

    def test_can_create_hidden_product(self, auth_client):
        response = auth_client.post(
            MY_PRODUCTS_URL, {**CREATE_PAYLOAD, 'status': HIDDEN}
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data['status'] == HIDDEN


class TestMyProductUpdate(ProductAPITest):
    def test_hides_and_unhides_product(self, auth_client, user):
        product = ProductFactory(seller=user)

        hidden = auth_client.patch(
            self.my_product_url(product), {'status': HIDDEN}
        )
        shown = auth_client.patch(
            self.my_product_url(product), {'status': 'active'}
        )

        assert hidden.data['status'] == HIDDEN
        assert shown.data['status'] == Product.Status.ACTIVE

    def test_setting_quantity_to_zero_marks_sold_out(self, auth_client, user):
        product = ProductFactory(seller=user)

        response = auth_client.patch(
            self.my_product_url(product), {'quantity': 0}
        )

        assert response.data['status'] == SOLD_OUT

    def test_rejects_setting_sold_out_directly(self, auth_client, user):
        product = ProductFactory(seller=user)

        response = auth_client.patch(
            self.my_product_url(product), {'status': SOLD_OUT}
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        product.refresh_from_db()
        assert product.status == Product.Status.ACTIVE

    def test_restocking_sold_out_product_reactivates_it(
        self, auth_client, user
    ):
        product = ProductFactory(seller=user, quantity=0)

        response = auth_client.patch(
            self.my_product_url(product), {'quantity': 3}
        )

        assert response.data['status'] == Product.Status.ACTIVE

    def test_patch_changes_only_sent_fields(self, auth_client, user):
        product = ProductFactory(seller=user, title='Old title', city='Lahore')

        response = auth_client.patch(
            self.my_product_url(product), {'title': 'New title'}
        )

        assert response.status_code == status.HTTP_200_OK
        product.refresh_from_db()
        assert product.title == 'New title'
        assert product.city == 'Lahore'

    def test_other_users_product_returns_404(self, auth_client):
        product = ProductFactory()

        responses = [
            auth_client.get(self.my_product_url(product)),
            auth_client.patch(
                self.my_product_url(product), {'title': 'Mine now'}
            ),
            auth_client.delete(self.my_product_url(product)),
        ]

        assert all(
            response.status_code == status.HTTP_404_NOT_FOUND
            for response in responses
        )
        product.refresh_from_db()
        assert product.title != 'Mine now'
        assert not product.is_deleted

    def test_put_is_not_allowed(self, auth_client, user):
        product = ProductFactory(seller=user)

        response = auth_client.put(
            self.my_product_url(product), CREATE_PAYLOAD
        )

        assert response.status_code == status.HTTP_405_METHOD_NOT_ALLOWED

    def test_delete_soft_deletes_product_and_images(self, auth_client, user):
        image = ProductImageFactory(product=ProductFactory(seller=user))

        response = auth_client.delete(self.my_product_url(image.product))

        assert response.status_code == status.HTTP_204_NO_CONTENT
        image.refresh_from_db()
        assert image.product.is_deleted
        assert image.is_deleted


class TestMyProductImages(ProductAPITest):
    def test_uploads_append_in_order(self, auth_client, user, make_image):
        product = ProductFactory(seller=user)

        first = auth_client.post(
            self.images_url(product),
            {'image': make_image()},
            format='multipart',
        )
        second = auth_client.post(
            self.images_url(product),
            {'image': make_image()},
            format='multipart',
        )

        assert first.status_code == status.HTTP_201_CREATED
        assert (first.data['position'], second.data['position']) == (0, 1)
        stored = ProductImage.objects.get(pk=first.data['id'])
        assert stored.image.name.startswith('products/')
        assert default_storage.exists(stored.image.name)
        assert first.data['image'] == (
            f'http://testserver/media/{stored.image.name}'
        )

    def test_rejects_a_file_that_is_not_an_image(self, auth_client, user):
        product = ProductFactory(seller=user)

        response = auth_client.post(
            self.images_url(product),
            {'image': SimpleUploadedFile('photo.png', b'not an image')},
            format='multipart',
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {'image'}
        assert not ProductImage.objects.filter(product=product).exists()

    def test_rejects_more_than_max_images(self, auth_client, user, make_image):
        product = ProductFactory(seller=user)
        ProductImageFactory.create_batch(MAX_PRODUCT_IMAGES, product=product)

        response = auth_client.post(
            self.images_url(product),
            {'image': make_image()},
            format='multipart',
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'at most 5 images' in str(response.data['image'])

    def test_deleted_images_free_up_slots(self, auth_client, user, make_image):
        product = ProductFactory(seller=user)
        images = ProductImageFactory.create_batch(
            MAX_PRODUCT_IMAGES, product=product
        )
        images[0].delete()

        response = auth_client.post(
            self.images_url(product),
            {'image': make_image()},
            format='multipart',
        )

        assert response.status_code == status.HTTP_201_CREATED

    def test_rejects_unsupported_format(self, auth_client, user, make_image):
        product = ProductFactory(seller=user)

        response = auth_client.post(
            self.images_url(product),
            {'image': make_image('GIF', 'image.gif')},
            format='multipart',
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_cannot_upload_to_other_users_product(
        self, auth_client, make_image
    ):
        product = ProductFactory()

        response = auth_client.post(
            self.images_url(product),
            {'image': make_image()},
            format='multipart',
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert not ProductImage.objects.filter(product=product).exists()

    def test_reorders_image(self, auth_client, user):
        image = ProductImageFactory(product=ProductFactory(seller=user))

        response = auth_client.patch(self.image_url(image), {'position': 4})

        assert response.status_code == status.HTTP_200_OK
        image.refresh_from_db()
        assert image.position == 4

    def test_deletes_image(self, auth_client, user):
        image = ProductImageFactory(product=ProductFactory(seller=user))

        response = auth_client.delete(self.image_url(image))

        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert ProductImage.all_objects.get(pk=image.pk).is_deleted

    def test_other_users_image_returns_404(self, auth_client):
        image = ProductImageFactory()

        response = auth_client.delete(self.image_url(image))

        assert response.status_code == status.HTTP_404_NOT_FOUND
        image.refresh_from_db()
        assert not image.is_deleted

    def test_rejects_oversized_image(
        self, auth_client, user, make_image, monkeypatch
    ):
        monkeypatch.setattr('core.validators.MAX_IMAGE_SIZE_MB', 0)
        product = ProductFactory(seller=user)

        response = auth_client.post(
            self.images_url(product),
            {'image': make_image()},
            format='multipart',
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not ProductImage.objects.filter(product=product).exists()

    def test_rejects_missing_image(self, auth_client, user):
        product = ProductFactory(seller=user)

        response = auth_client.post(
            self.images_url(product), {}, format='multipart'
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {'image'}

    def test_rejects_negative_position(self, auth_client, user):
        image = ProductImageFactory(product=ProductFactory(seller=user))

        response = auth_client.patch(self.image_url(image), {'position': -1})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        image.refresh_from_db()
        assert image.position != -1

    def test_upload_requires_authentication(self, api_client, make_image):
        product = ProductFactory()

        response = api_client.post(
            self.images_url(product),
            {'image': make_image()},
            format='multipart',
        )

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_upload_of_bad_file_to_other_users_product_returns_404(
        self, auth_client
    ):
        product = ProductFactory()

        response = auth_client.post(
            self.images_url(product),
            {'image': 'not-a-file'},
            format='multipart',
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND
