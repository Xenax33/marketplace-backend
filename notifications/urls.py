from django.urls import path

from notifications.views import (
    NotificationListAPIView,
    NotificationMarkAllReadAPIView,
    NotificationUnreadCountAPIView,
    NotificationUpdateAPIView,
)

urlpatterns = [
    path(
        '',
        NotificationListAPIView.as_view(),
        name='notification_list',
    ),
    path(
        'unread-count/',
        NotificationUnreadCountAPIView.as_view(),
        name='notification_unread_count',
    ),
    path(
        'mark-all-read/',
        NotificationMarkAllReadAPIView.as_view(),
        name='notification_mark_all_read',
    ),
    path(
        '<int:pk>/',
        NotificationUpdateAPIView.as_view(),
        name='notification_detail',
    ),
]
