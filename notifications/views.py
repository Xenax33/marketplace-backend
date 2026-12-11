from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.generics import (
    GenericAPIView,
    ListAPIView,
    RetrieveAPIView,
    UpdateAPIView,
)
from rest_framework.response import Response

from notifications.filters import NotificationFilter
from notifications.models import Notification
from notifications.serializers import (
    MarkAllReadSerializer,
    NotificationSerializer,
    UnreadCountSerializer,
)


class OwnNotificationsMixin:
    def get_queryset(self):
        return Notification.objects.filter(recipient_id=self.request.user.pk)


class NotificationListAPIView(OwnNotificationsMixin, ListAPIView):
    serializer_class = NotificationSerializer
    filter_backends = (DjangoFilterBackend,)
    filterset_class = NotificationFilter

    def get_queryset(self):
        return super().get_queryset().order_by('-created_at', '-pk')


class NotificationUnreadCountAPIView(OwnNotificationsMixin, RetrieveAPIView):
    serializer_class = UnreadCountSerializer

    def get_object(self):
        unread = self.get_queryset().filter(read_at__isnull=True)
        return {'unread_count': unread.count()}


class NotificationUpdateAPIView(OwnNotificationsMixin, UpdateAPIView):
    serializer_class = NotificationSerializer
    http_method_names = ('patch', 'options')


class NotificationMarkAllReadAPIView(OwnNotificationsMixin, GenericAPIView):
    serializer_class = MarkAllReadSerializer

    @extend_schema(request=None, responses=MarkAllReadSerializer)
    def post(self, request):
        now = timezone.now()
        marked_read = (
            self.get_queryset()
            .filter(read_at__isnull=True)
            .update(read_at=now, updated_at=now)
        )
        return Response(
            {'marked_read': marked_read}, status=status.HTTP_200_OK
        )
