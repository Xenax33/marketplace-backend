import pytest
from django.utils import timezone

from chat.models import Conversation, Message
from chat.tests.factories import ConversationFactory, MessageFactory
from notifications.models import Notification
from products.tests.factories import ProductFactory
from users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


class TestConversationStart:
    def test_creates_the_conversation_with_the_first_message(self):
        buyer = UserFactory()
        product = ProductFactory()

        conversation = Conversation.objects.start(buyer, product, 'Hi!')

        assert (conversation.buyer, conversation.product) == (buyer, product)
        message = conversation.messages.get()
        assert (message.sender, message.body) == (buyer, 'Hi!')

    def test_reuses_the_existing_conversation(self):
        existing = ConversationFactory()

        conversation = Conversation.objects.start(
            existing.buyer, existing.product, 'Me again'
        )

        assert conversation.pk == existing.pk
        assert Conversation.objects.count() == 1

    def test_another_buyer_gets_a_separate_conversation(self):
        existing = ConversationFactory()

        conversation = Conversation.objects.start(
            UserFactory(), existing.product, 'Hello'
        )

        assert conversation.pk != existing.pk


class TestSendMessage:
    def test_first_unread_message_notifies_the_other_participant(self):
        conversation = ConversationFactory()

        conversation.send_message(conversation.buyer, 'Is it new?')

        notification = Notification.objects.get()
        assert notification.recipient_id == conversation.product.seller_id
        assert notification.conversation == conversation
        assert notification.message == (
            f'{conversation.buyer.username} sent you a message about '
            f'"{conversation.product.title}".'
        )

    def test_more_messages_in_the_same_unread_streak_do_not_notify(self):
        conversation = ConversationFactory()
        conversation.send_message(conversation.buyer, 'One')

        conversation.send_message(conversation.buyer, 'Two')

        assert Notification.objects.count() == 1

    def test_a_new_streak_after_reading_notifies_again(self):
        conversation = ConversationFactory()
        seller = conversation.product.seller
        conversation.send_message(conversation.buyer, 'One')
        conversation.mark_read_for(seller)

        conversation.send_message(conversation.buyer, 'Two')

        assert Notification.objects.count() == 2

    def test_seller_reply_notifies_the_buyer(self):
        conversation = ConversationFactory()

        conversation.send_message(conversation.product.seller, 'Yes')

        assert Notification.objects.get().recipient == conversation.buyer


class TestMarkReadFor:
    def test_marks_only_the_other_persons_unread_messages(self):
        conversation = ConversationFactory()
        seller = conversation.product.seller
        from_buyer = MessageFactory.create_batch(2, conversation=conversation)
        from_seller = MessageFactory(conversation=conversation, sender=seller)

        marked = conversation.mark_read_for(seller)

        assert marked == 2
        assert all(
            Message.objects.get(pk=message.pk).is_read
            for message in from_buyer
        )
        from_seller.refresh_from_db()
        assert not from_seller.is_read

    def test_already_read_messages_are_not_counted(self):
        conversation = ConversationFactory()
        MessageFactory(conversation=conversation, read_at=timezone.now())

        assert conversation.mark_read_for(conversation.product.seller) == 0

    def test_never_touches_other_conversations(self):
        conversation = ConversationFactory()
        other = MessageFactory()

        conversation.mark_read_for(conversation.product.seller)

        other.refresh_from_db()
        assert not other.is_read
