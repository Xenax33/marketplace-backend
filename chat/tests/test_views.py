import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework import status

from chat.models import Conversation, Message
from chat.serializers import MAX_MESSAGE_LENGTH
from chat.tests.factories import ConversationFactory, MessageFactory
from notifications.models import Notification
from products.models import Product
from products.tests.factories import ProductFactory, ProductImageFactory

pytestmark = pytest.mark.django_db

CONVERSATIONS_URL = reverse('conversation_list_create')


class ChatAPITest:
    def messages_url(self, conversation):
        return reverse('message_list_create', args=[conversation.pk])

    def read_url(self, conversation):
        return reverse('conversation_mark_read', args=[conversation.pk])

    def detail_url(self, conversation):
        return reverse('conversation_detail', args=[conversation.pk])

    def start(self, client, product, body='Is this still available?'):
        return client.post(
            CONVERSATIONS_URL,
            {'product': product.pk, 'body': body},
            format='json',
        )

    def send(self, client, conversation, body):
        return client.post(
            self.messages_url(conversation), {'body': body}, format='json'
        )

    def as_user(self, api_client, user):
        api_client.force_authenticate(user=user)
        return api_client


class TestStartConversation(ChatAPITest):
    def test_creates_conversation_with_first_message(self, auth_client, user):
        product = ProductFactory()

        response = self.start(auth_client, product)

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data['product']['id'] == product.pk
        assert response.data['seller']['username'] == product.seller.username
        assert response.data['last_message']['body'] == (
            'Is this still available?'
        )
        assert response.data['last_message']['is_mine'] is True
        assert response.data['unread_count'] == 0
        conversation = Conversation.objects.get()
        assert conversation.buyer == user
        assert conversation.messages.count() == 1

    def test_reuses_existing_conversation(self, auth_client, user):
        product = ProductFactory()
        existing = ConversationFactory(buyer=user, product=product)

        response = self.start(auth_client, product, 'Me again')

        assert response.data['id'] == existing.pk
        assert Conversation.objects.count() == 1

    def test_allows_sold_out_product(self, auth_client):
        response = self.start(auth_client, ProductFactory(quantity=0))

        assert response.status_code == status.HTTP_201_CREATED

    def test_rejects_hidden_product(self, auth_client):
        response = self.start(
            auth_client, ProductFactory(status=Product.Status.HIDDEN)
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'product' in response.data

    def test_rejects_own_product(self, auth_client, user):
        response = self.start(auth_client, ProductFactory(seller=user))

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'your own product' in str(response.data['product'])

    @pytest.mark.parametrize(
        'body', ['', '   ', 'x' * (MAX_MESSAGE_LENGTH + 1)]
    )
    def test_rejects_invalid_body(self, auth_client, body):
        response = self.start(auth_client, ProductFactory(), body)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'body' in response.data
        assert not Conversation.objects.exists()

    def test_trims_whitespace(self, auth_client):
        self.start(auth_client, ProductFactory(), '  hello  ')

        assert Message.objects.get().body == 'hello'

    def test_accepts_body_of_maximum_length(self, auth_client):
        response = self.start(
            auth_client, ProductFactory(), 'x' * MAX_MESSAGE_LENGTH
        )

        assert response.status_code == status.HTTP_201_CREATED

    @pytest.mark.parametrize('product_id', [999999, 'abc', None])
    def test_rejects_invalid_product(self, auth_client, product_id):
        response = auth_client.post(
            CONVERSATIONS_URL,
            {'product': product_id, 'body': 'Hi'},
            format='json',
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {'product'}
        assert not Conversation.objects.exists()

    def test_rejects_deleted_product(self, auth_client):
        product = ProductFactory()
        product.delete()

        response = self.start(auth_client, product)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'product' in response.data

    def test_rejects_product_of_deleted_seller(self, auth_client):
        product = ProductFactory()
        product.seller.soft_delete()

        response = self.start(auth_client, product)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'product' in response.data

    def test_requires_mandatory_fields(self, auth_client):
        response = auth_client.post(CONVERSATIONS_URL, {}, format='json')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {'product', 'body'}

    def test_requires_authentication(self, api_client):
        response = self.start(api_client, ProductFactory())

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert not Conversation.objects.exists()


class TestInbox(ChatAPITest):
    def test_shows_conversations_as_buyer_and_seller(self, auth_client, user):
        as_buyer = ConversationFactory(buyer=user)
        MessageFactory(conversation=as_buyer)
        as_seller = ConversationFactory(product=ProductFactory(seller=user))
        MessageFactory(conversation=as_seller)
        MessageFactory()

        response = auth_client.get(CONVERSATIONS_URL)

        ids = {item['id'] for item in response.data['results']}
        assert ids == {as_buyer.pk, as_seller.pk}

    def test_orders_by_latest_message(self, auth_client, user):
        older = ConversationFactory(buyer=user)
        newer = ConversationFactory(buyer=user)
        MessageFactory(conversation=older)
        MessageFactory(conversation=newer)
        MessageFactory(conversation=older, body='bump')

        response = auth_client.get(CONVERSATIONS_URL)

        assert [item['id'] for item in response.data['results']] == [
            older.pk,
            newer.pk,
        ]
        assert response.data['results'][0]['last_message']['body'] == 'bump'

    def test_unread_count_only_counts_other_persons_unread(
        self, auth_client, user
    ):
        conversation = ConversationFactory(buyer=user)
        seller = conversation.product.seller
        MessageFactory(conversation=conversation, sender=user)
        MessageFactory.create_batch(
            2, conversation=conversation, sender=seller
        )
        MessageFactory(
            conversation=conversation, sender=seller, read_at=timezone.now()
        )

        response = auth_client.get(CONVERSATIONS_URL)

        [item] = response.data['results']
        assert item['unread_count'] == 2
        assert item['last_message']['is_mine'] is False

    def test_query_count_does_not_grow(
        self, auth_client, user, django_assert_num_queries
    ):
        for _ in range(4):
            conversation = ConversationFactory(buyer=user)
            ProductImageFactory(product=conversation.product)
            MessageFactory.create_batch(3, conversation=conversation)

        with django_assert_num_queries(3):
            auth_client.get(CONVERSATIONS_URL)

    def test_detail_for_participant_only(self, auth_client, user):
        mine = ConversationFactory(buyer=user)
        MessageFactory(conversation=mine)
        stranger = ConversationFactory()

        assert auth_client.get(self.detail_url(mine)).status_code == 200
        assert auth_client.get(self.detail_url(stranger)).status_code == 404

    def test_ignores_deleted_messages_for_ordering(self, auth_client, user):
        first = ConversationFactory(buyer=user)
        second = ConversationFactory(buyer=user)
        MessageFactory(conversation=first, body='visible')
        MessageFactory(conversation=second)
        MessageFactory(conversation=first, body='removed').soft_delete()

        response = auth_client.get(CONVERSATIONS_URL)

        results = response.data['results']
        assert [item['id'] for item in results] == [second.pk, first.pk]
        assert results[1]['last_message']['body'] == 'visible'


class TestMessages(ChatAPITest):
    def test_lists_newest_first(self, auth_client, user):
        conversation = ConversationFactory(buyer=user)
        first = MessageFactory(conversation=conversation)
        second = MessageFactory(conversation=conversation)

        response = auth_client.get(self.messages_url(conversation))

        assert [m['id'] for m in response.data['results']] == [
            second.pk,
            first.pk,
        ]

    def test_after_returns_only_newer_messages(self, auth_client, user):
        conversation = ConversationFactory(buyer=user)
        seen = MessageFactory(conversation=conversation)
        new = MessageFactory(conversation=conversation)

        response = auth_client.get(
            self.messages_url(conversation), {'after': seen.pk}
        )

        assert [m['id'] for m in response.data['results']] == [new.pk]

    def test_invalid_after_returns_400(self, auth_client, user):
        conversation = ConversationFactory(buyer=user)

        response = auth_client.get(
            self.messages_url(conversation), {'after': 'latest'}
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {'after'}

    @pytest.mark.parametrize(
        'body', ['', '   ', 'x' * (MAX_MESSAGE_LENGTH + 1)]
    )
    def test_rejects_invalid_body(self, auth_client, user, body):
        conversation = ConversationFactory(buyer=user)

        response = self.send(auth_client, conversation, body)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {'body'}
        assert not conversation.messages.exists()

    def test_accepts_body_of_maximum_length(self, auth_client, user):
        conversation = ConversationFactory(buyer=user)

        response = self.send(
            auth_client, conversation, 'x' * MAX_MESSAGE_LENGTH
        )

        assert response.status_code == status.HTTP_201_CREATED

    def test_unknown_conversation_returns_404(self, auth_client):
        response = auth_client.get(
            reverse('message_list_create', args=[999999])
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_requires_authentication(self, api_client):
        conversation = ConversationFactory()

        responses = [
            api_client.get(self.messages_url(conversation)),
            self.send(api_client, conversation, 'Hi'),
        ]

        assert all(
            r.status_code == status.HTTP_401_UNAUTHORIZED for r in responses
        )
        assert not conversation.messages.exists()

    def test_seller_can_reply(self, api_client):
        conversation = ConversationFactory()
        seller = conversation.product.seller

        response = self.send(
            self.as_user(api_client, seller), conversation, 'Yes!'
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data['is_mine'] is True
        assert conversation.messages.get().sender == seller

    def test_strangers_get_404(self, auth_client):
        conversation = ConversationFactory()

        responses = [
            auth_client.get(self.messages_url(conversation)),
            self.send(auth_client, conversation, 'Hi'),
            auth_client.post(self.read_url(conversation)),
        ]

        assert all(
            r.status_code == status.HTTP_404_NOT_FOUND for r in responses
        )
        assert not conversation.messages.exists()

    def test_chat_continues_after_product_is_deleted(self, auth_client, user):
        conversation = ConversationFactory(buyer=user)
        conversation.product.delete()

        response = self.send(
            auth_client, conversation, 'Can you still ship it?'
        )

        assert response.status_code == status.HTTP_201_CREATED

    def test_query_count_does_not_grow(
        self, auth_client, user, django_assert_num_queries
    ):
        conversation = ConversationFactory(buyer=user)
        MessageFactory.create_batch(5, conversation=conversation)

        with django_assert_num_queries(3):
            auth_client.get(self.messages_url(conversation))


class TestMarkRead(ChatAPITest):
    def test_marks_only_the_other_persons_messages(self, auth_client, user):
        conversation = ConversationFactory(buyer=user)
        mine = MessageFactory(conversation=conversation, sender=user)
        theirs = MessageFactory.create_batch(
            2, conversation=conversation, sender=conversation.product.seller
        )

        response = auth_client.post(self.read_url(conversation))

        assert response.data == {'marked_read': 2}
        mine.refresh_from_db()
        assert mine.read_at is None
        assert all(
            Message.objects.get(pk=m.pk).read_at is not None for m in theirs
        )

    def test_reading_messages_does_not_mark_them(self, auth_client, user):
        conversation = ConversationFactory(buyer=user)
        message = MessageFactory(
            conversation=conversation, sender=conversation.product.seller
        )

        auth_client.get(self.messages_url(conversation))

        message.refresh_from_db()
        assert message.read_at is None

    def test_nothing_unread_marks_zero(self, auth_client, user):
        conversation = ConversationFactory(buyer=user)
        MessageFactory(conversation=conversation, sender=user)

        response = auth_client.post(self.read_url(conversation))

        assert response.data == {'marked_read': 0}

    def test_requires_authentication(self, api_client):
        conversation = ConversationFactory()
        message = MessageFactory(
            conversation=conversation, sender=conversation.product.seller
        )

        response = api_client.post(self.read_url(conversation))

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        message.refresh_from_db()
        assert message.read_at is None


class TestMessageNotifications(ChatAPITest):
    def test_first_unread_message_notifies_once(self, auth_client, user):
        product = ProductFactory()

        self.start(auth_client, product, 'Hi')
        conversation = Conversation.objects.get()
        self.send(auth_client, conversation, 'Still there?')
        self.send(auth_client, conversation, 'Hello?')

        notification = Notification.objects.get()
        assert notification.recipient == product.seller
        assert notification.notification_type == (
            Notification.Type.NEW_MESSAGE
        )
        assert notification.conversation == conversation
        assert notification.message == (
            f'{user.username} sent you a message about "{product.title}".'
        )

    def test_notifies_again_after_recipient_reads(self, api_client, user):
        conversation = ConversationFactory(buyer=user)
        seller = conversation.product.seller
        self.send(self.as_user(api_client, user), conversation, 'First')

        self.as_user(api_client, seller).post(self.read_url(conversation))
        self.send(self.as_user(api_client, user), conversation, 'Second')

        assert Notification.objects.filter(recipient=seller).count() == 2

    def test_reply_notifies_the_buyer(self, api_client, user):
        conversation = ConversationFactory(buyer=user)
        MessageFactory(conversation=conversation, sender=user)

        self.send(
            self.as_user(api_client, conversation.product.seller),
            conversation,
            'Yes',
        )

        assert Notification.objects.get().recipient == user
