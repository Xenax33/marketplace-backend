import pytest

from chat.models import Conversation, Message
from chat.tests.factories import ConversationFactory
from core.tests.helpers import run_in_parallel
from notifications.models import Notification
from products.tests.factories import ProductFactory
from users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db(transaction=True)


class TestChatConcurrency:
    def test_parallel_chat_starts_share_one_conversation(self):
        buyer = UserFactory()
        product = ProductFactory()

        outcomes = run_in_parallel(
            *[
                lambda: Conversation.objects.start(
                    buyer, product, 'Still available?'
                )
            ]
            * 2
        )

        assert outcomes == ['ok', 'ok']
        assert (
            Conversation.objects.filter(buyer=buyer, product=product).count()
            == 1
        )
        assert Message.objects.count() == 2

    def test_parallel_messages_send_one_notification(self):
        conversation = ConversationFactory()

        outcomes = run_in_parallel(
            *[
                lambda: Conversation.objects.get(
                    pk=conversation.pk
                ).send_message(conversation.buyer, 'Hello?')
            ]
            * 3
        )

        assert outcomes == ['ok', 'ok', 'ok']
        assert conversation.messages.count() == 3
        assert Notification.objects.count() == 1
