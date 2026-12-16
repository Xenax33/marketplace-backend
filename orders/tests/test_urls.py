import pytest
from django.urls import resolve, reverse


class TestOrderURLs:
    @pytest.mark.parametrize(
        ('name', 'args', 'path'),
        [
            ('checkout', [], '/api/orders/checkout/'),
            ('order_list', [], '/api/orders/'),
            ('order_detail', [7], '/api/orders/7/'),
            ('sale_list', [], '/api/orders/sales/'),
            ('sale_detail', [7], '/api/orders/sales/7/'),
        ],
    )
    def test_routes_live_under_the_orders_prefix(self, name, args, path):
        assert reverse(name, args=args) == path
        assert resolve(path).url_name == name

    @pytest.mark.parametrize('old_path', ['/api/checkout/', '/api/sales/'])
    def test_old_unprefixed_paths_are_gone(self, client, old_path):
        assert client.get(old_path).status_code == 404
