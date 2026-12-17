from django.contrib import admin

from core.admin import SoftDeleteAdminMixin
from wishlist.models import WishlistItem


@admin.register(WishlistItem)
class WishlistItemAdmin(SoftDeleteAdminMixin, admin.ModelAdmin):
    list_display = ('id', 'user', 'product', 'created_at', 'is_deleted')
    list_select_related = ('user', 'product')
    search_fields = ('user__username', 'product__title')
    raw_id_fields = ('user', 'product')
    ordering = ('-created_at',)
    readonly_fields = ('created_at', 'updated_at', 'deleted_at')
