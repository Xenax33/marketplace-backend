import pytest
from django.urls import resolve, reverse


class TestCartURLs:
    @pytest.mark.parametrize(
        ('name', 'args', 'path'),
        [
            ('cart_detail', [], '/api/cart/'),
            ('cart_item_create', [], '/api/cart/items/'),
            ('cart_item_detail', [7], '/api/cart/items/7/'),
        ],
    )
    def test_routes_live_under_the_cart_prefix(self, name, args, path):
        assert reverse(name, args=args) == path
        assert resolve(path).url_name == name
