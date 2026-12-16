import factory

from notifications.models import Notification
from users.tests.factories import UserFactory


class NotificationFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Notification

    recipient = factory.SubFactory(UserFactory)
    notification_type = Notification.Type.NEW_ORDER
    message = factory.Faker('sentence')
