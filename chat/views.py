from django.shortcuts import get_object_or_404
from django.utils.functional import cached_property
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import status
from rest_framework.generics import (
    GenericAPIView,
    ListCreateAPIView,
    RetrieveAPIView,
)
from rest_framework.response import Response

from chat import services
from chat.filters import MessageFilter
from chat.models import Conversation, Message
from chat.serializers import (
    ConversationSerializer,
    ConversationStartSerializer,
    MarkReadSerializer,
    MessageSerializer,
)


class InboxQuerysetMixin:
    def get_queryset(self):
        user_id = self.request.user.pk
        return Conversation.objects.for_participant(
            user_id
        ).with_inbox_details(user_id)


@extend_schema_view(
    post=extend_schema(responses={201: ConversationSerializer})
)
class ConversationListCreateAPIView(InboxQuerysetMixin, ListCreateAPIView):
    def get_queryset(self):
        return super().get_queryset().order_by('-last_message_at', '-pk')

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return ConversationStartSerializer
        return ConversationSerializer


class ConversationRetrieveAPIView(InboxQuerysetMixin, RetrieveAPIView):
    serializer_class = ConversationSerializer


class ConversationAccessMixin:
    @cached_property
    def conversation(self):
        return get_object_or_404(
            Conversation.objects.for_participant(
                self.request.user.pk
            ).select_related('product'),
            pk=self.kwargs['conversation_pk'],
        )


class MessageListCreateAPIView(ConversationAccessMixin, ListCreateAPIView):
    queryset = Message.objects.none()
    serializer_class = MessageSerializer
    filter_backends = (DjangoFilterBackend,)
    filterset_class = MessageFilter

    def get_queryset(self):
        return self.conversation.messages.order_by('-created_at', '-pk')

    def perform_create(self, serializer):
        serializer.save(
            conversation=self.conversation, sender=self.request.user
        )


class ConversationMarkReadAPIView(ConversationAccessMixin, GenericAPIView):
    serializer_class = MarkReadSerializer

    @extend_schema(request=None, responses=MarkReadSerializer)
    def post(self, request, conversation_pk):
        marked_read = services.mark_conversation_read(
            self.conversation, request.user
        )
        return Response(
            {'marked_read': marked_read}, status=status.HTTP_200_OK
        )
