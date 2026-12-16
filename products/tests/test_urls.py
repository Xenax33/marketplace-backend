import pytest
from django.urls import resolve, reverse


class TestProductURLs:
    @pytest.mark.parametrize(
        ('name', 'args', 'path'),
        [
            ('product_list', [], '/api/products/'),
            ('product_detail', [7], '/api/products/7/'),
            ('category_list', [], '/api/products/categories/'),
            ('my_product_list_create', [], '/api/products/my-products/'),
            ('my_product_detail', [7], '/api/products/my-products/7/'),
            (
                'my_product_image_create',
                [7],
                '/api/products/my-products/7/images/',
            ),
            (
                'my_product_image_detail',
                [7, 3],
                '/api/products/my-products/7/images/3/',
            ),
        ],
    )
    def test_routes_live_under_the_products_prefix(self, name, args, path):
        assert reverse(name, args=args) == path
        assert resolve(path).url_name == name

    @pytest.mark.parametrize(
        'old_path', ['/api/categories/', '/api/my-products/']
    )
    def test_old_unprefixed_paths_are_gone(self, client, old_path):
        assert client.get(old_path).status_code == 404
