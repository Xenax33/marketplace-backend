import pytest
from django.urls import resolve, reverse


class TestNotificationURLs:
    @pytest.mark.parametrize(
        ('name', 'args', 'path'),
        [
            ('notification_list', [], '/api/notifications/'),
            (
                'notification_unread_count',
                [],
                '/api/notifications/unread-count/',
            ),
            (
                'notification_mark_all_read',
                [],
                '/api/notifications/mark-all-read/',
            ),
            ('notification_detail', [7], '/api/notifications/7/'),
        ],
    )
    def test_routes_live_under_the_notifications_prefix(
        self, name, args, path
    ):
        assert reverse(name, args=args) == path
        assert resolve(path).url_name == name
