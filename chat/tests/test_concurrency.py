import threading

import pytest
from django.db import connection

from chat import services
from chat.models import Conversation, Message
from chat.tests.factories import ConversationFactory
from notifications.models import Notification
from products.tests.factories import ProductFactory
from users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db(transaction=True)


def run_in_parallel(job, count):
    barrier = threading.Barrier(count)

    def run():
        try:
            barrier.wait()
            job()
        finally:
            connection.close()

    threads = [threading.Thread(target=run) for _ in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()


class TestChatConcurrency:
    def test_parallel_chat_starts_share_one_conversation(self):
        buyer = UserFactory()
        product = ProductFactory()

        run_in_parallel(
            lambda: services.start_conversation(
                buyer, product, 'Still available?'
            ),
            count=2,
        )

        assert (
            Conversation.objects.filter(buyer=buyer, product=product).count()
            == 1
        )
        assert Message.objects.count() == 2

    def test_parallel_messages_send_one_notification(self):
        conversation = ConversationFactory()

        run_in_parallel(
            lambda: services.send_message(
                conversation, conversation.buyer, 'Hello?'
            ),
            count=3,
        )

        assert conversation.messages.count() == 3
        assert Notification.objects.count() == 1
