from django.contrib import admin

from core.admin import SoftDeleteAdminMixin
from notifications.models import Notification


@admin.register(Notification)
class NotificationAdmin(SoftDeleteAdminMixin, admin.ModelAdmin):
    list_display = (
        'recipient',
        'notification_type',
        'order',
        'read_at',
        'created_at',
        'is_deleted',
    )
    list_filter = ('notification_type',)
    list_select_related = ('recipient', 'order')
    search_fields = ('recipient__username', 'message')
    raw_id_fields = ('recipient', 'order', 'conversation', 'product')
    ordering = ('-created_at',)
    readonly_fields = ('created_at', 'updated_at', 'deleted_at')
