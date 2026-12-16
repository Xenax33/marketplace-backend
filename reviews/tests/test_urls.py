import pytest
from django.urls import resolve, reverse


class TestReviewURLs:
    @pytest.mark.parametrize(
        ('name', 'args', 'path'),
        [
            ('order_review_create', [7], '/api/reviews/orders/7/'),
            ('seller_review_list', ['ali'], '/api/reviews/sellers/ali/'),
        ],
    )
    def test_routes_live_under_the_reviews_prefix(self, name, args, path):
        assert reverse(name, args=args) == path
        assert resolve(path).url_name == name

    @pytest.mark.parametrize(
        'old_path', ['/api/orders/7/review/', '/api/users/ali/reviews/']
    )
    def test_old_nested_paths_are_gone(self, client, old_path):
        assert client.get(old_path).status_code == 404
