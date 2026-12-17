import pytest
from django.urls import resolve, reverse


class TestWishlistUrls:
    @pytest.mark.parametrize(
        ('name', 'args', 'path'),
        [
            ('wishlist_item_list_create', [], '/api/wishlist/'),
            ('wishlist_item_destroy', [7], '/api/wishlist/7/'),
        ],
    )
    def test_reverse_and_resolve(self, name, args, path):
        assert reverse(name, args=args) == path
        assert resolve(path).url_name == name
