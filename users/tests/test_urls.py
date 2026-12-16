import pytest
from django.urls import resolve, reverse


class TestUserURLs:
    @pytest.mark.parametrize(
        ('name', 'path'),
        [
            ('signup', '/api/users/auth/signup/'),
            ('signup_verify', '/api/users/auth/signup/verify/'),
            ('login', '/api/users/auth/login/'),
            ('login_verify', '/api/users/auth/login/verify/'),
            ('token_refresh', '/api/users/auth/token/refresh/'),
            ('logout', '/api/users/auth/logout/'),
            ('me', '/api/users/me/'),
            ('me_address', '/api/users/me/address/'),
        ],
    )
    def test_routes_live_under_the_users_prefix(self, name, path):
        assert reverse(name) == path
        assert resolve(path).url_name == name

    @pytest.mark.parametrize(
        'old_path', ['/api/auth/signup/', '/api/auth/login/']
    )
    def test_old_unprefixed_paths_are_gone(self, client, old_path):
        assert client.post(old_path).status_code == 404
