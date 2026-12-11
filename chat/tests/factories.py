import factory

from chat.models import Conversation, Message
from products.tests.factories import ProductFactory
from users.tests.factories import UserFactory


class ConversationFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Conversation

    product = factory.SubFactory(ProductFactory)
    buyer = factory.SubFactory(UserFactory)


class MessageFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Message

    conversation = factory.SubFactory(ConversationFactory)
    sender = factory.SelfAttribute('conversation.buyer')
    body = factory.Faker('sentence')
