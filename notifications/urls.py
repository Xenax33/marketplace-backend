from django.urls import path

from notifications.views import (
    NotificationListAPIView,
    NotificationMarkAllReadAPIView,
    NotificationUnreadCountAPIView,
    NotificationUpdateAPIView,
)

urlpatterns = [
    path(
        'notifications/',
        NotificationListAPIView.as_view(),
        name='notification_list',
    ),
    path(
        'notifications/unread-count/',
        NotificationUnreadCountAPIView.as_view(),
        name='notification_unread_count',
    ),
    path(
        'notifications/mark-all-read/',
        NotificationMarkAllReadAPIView.as_view(),
        name='notification_mark_all_read',
    ),
    path(
        'notifications/<int:pk>/',
        NotificationUpdateAPIView.as_view(),
        name='notification_detail',
    ),
]
