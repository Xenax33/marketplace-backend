from django.urls import path

from chat.views import (
    ConversationListCreateAPIView,
    ConversationMarkReadAPIView,
    ConversationRetrieveAPIView,
    MessageListCreateAPIView,
)

urlpatterns = [
    path(
        'conversations/',
        ConversationListCreateAPIView.as_view(),
        name='conversation_list_create',
    ),
    path(
        'conversations/<int:pk>/',
        ConversationRetrieveAPIView.as_view(),
        name='conversation_detail',
    ),
    path(
        'conversations/<int:conversation_pk>/messages/',
        MessageListCreateAPIView.as_view(),
        name='message_list_create',
    ),
    path(
        'conversations/<int:conversation_pk>/read/',
        ConversationMarkReadAPIView.as_view(),
        name='conversation_mark_read',
    ),
]
