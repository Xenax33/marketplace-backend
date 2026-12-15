import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from chat.tests.factories import ConversationFactory, MessageFactory

pytestmark = pytest.mark.django_db

CONVERSATION_CHANGELIST = reverse('admin:chat_conversation_changelist')
MESSAGE_CHANGELIST = reverse('admin:chat_message_changelist')


def count_queries(client, url):
    with CaptureQueriesContext(connection) as context:
        client.get(url)
    return len(context.captured_queries)


class TestConversationAdmin:
    def test_columns_are_real_fields_with_id_first(self, admin_client):
        conversation = ConversationFactory()

        response = admin_client.get(CONVERSATION_CHANGELIST)

        assert response.context['cl'].list_display == [
            'action_checkbox',
            'id',
            'buyer',
            'product',
            'created_at',
            'is_deleted',
        ]
        assert (
            reverse('admin:chat_conversation_change', args=[conversation.pk])
            in response.content.decode()
        )

    def test_changelist_has_no_n_plus_one(self, admin_client):
        ConversationFactory()
        queries_with_one = count_queries(admin_client, CONVERSATION_CHANGELIST)

        ConversationFactory.create_batch(5)

        assert count_queries(admin_client, CONVERSATION_CHANGELIST) == (
            queries_with_one
        )


class TestMessageAdmin:
    def test_columns_are_real_fields_with_id_first(self, admin_client):
        message = MessageFactory()

        response = admin_client.get(MESSAGE_CHANGELIST)

        assert response.context['cl'].list_display == [
            'action_checkbox',
            'id',
            'sender',
            'conversation',
            'read_at',
            'created_at',
            'is_deleted',
        ]
        assert (
            reverse('admin:chat_message_change', args=[message.pk])
            in response.content.decode()
        )

    def test_changelist_has_no_n_plus_one(self, admin_client):
        MessageFactory()
        queries_with_one = count_queries(admin_client, MESSAGE_CHANGELIST)

        MessageFactory.create_batch(5)

        assert count_queries(admin_client, MESSAGE_CHANGELIST) == (
            queries_with_one
        )
