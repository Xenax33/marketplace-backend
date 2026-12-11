from django.contrib import admin

from chat.models import Conversation, Message
from core.admin import SoftDeleteAdminMixin


@admin.register(Conversation)
class ConversationAdmin(SoftDeleteAdminMixin, admin.ModelAdmin):
    list_display = ('__str__', 'buyer', 'product', 'created_at', 'is_deleted')
    list_select_related = ('buyer', 'product')
    search_fields = ('buyer__username', 'product__title')
    raw_id_fields = ('buyer', 'product')
    ordering = ('-created_at',)
    readonly_fields = ('created_at', 'updated_at', 'deleted_at')


@admin.register(Message)
class MessageAdmin(SoftDeleteAdminMixin, admin.ModelAdmin):
    list_display = (
        '__str__',
        'sender',
        'conversation',
        'read_at',
        'created_at',
        'is_deleted',
    )
    list_select_related = ('sender', 'conversation')
    search_fields = ('sender__username', 'body')
    raw_id_fields = ('sender', 'conversation')
    ordering = ('-created_at',)
    readonly_fields = ('created_at', 'updated_at', 'deleted_at')
