import pytest
from django.urls import resolve, reverse


class TestChatURLs:
    @pytest.mark.parametrize(
        ('name', 'args', 'path'),
        [
            ('conversation_list_create', [], '/api/chat/conversations/'),
            ('conversation_detail', [7], '/api/chat/conversations/7/'),
            (
                'message_list_create',
                [7],
                '/api/chat/conversations/7/messages/',
            ),
            (
                'conversation_mark_read',
                [7],
                '/api/chat/conversations/7/read/',
            ),
        ],
    )
    def test_routes_live_under_the_chat_prefix(self, name, args, path):
        assert reverse(name, args=args) == path
        assert resolve(path).url_name == name

    def test_old_unprefixed_path_is_gone(self, client):
        assert client.get('/api/conversations/').status_code == 404
