from django.contrib import admin

from cart.models import CartItem
from core.admin import SoftDeleteAdminMixin


@admin.register(CartItem)
class CartItemAdmin(SoftDeleteAdminMixin, admin.ModelAdmin):
    list_display = ('user', 'listing', 'quantity', 'created_at', 'is_deleted')
    list_select_related = ('user', 'listing')
    search_fields = ('user__username', 'listing__title')
    raw_id_fields = ('user', 'listing')
    ordering = ('-created_at',)
    readonly_fields = ('created_at', 'updated_at', 'deleted_at')
