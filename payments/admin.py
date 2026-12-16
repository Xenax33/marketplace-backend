from django.contrib import admin

from core.admin import SoftDeleteAdminMixin
from payments.models import Payment


@admin.register(Payment)
class PaymentAdmin(SoftDeleteAdminMixin, admin.ModelAdmin):
    list_display = (
        'id',
        'order',
        'method',
        'status',
        'amount',
        'card_last4',
        'paid_at',
        'is_deleted',
    )
    list_filter = ('method', 'status')
    list_select_related = ('order',)
    search_fields = ('transaction_id', 'order__id')
    ordering = ('-created_at',)
    readonly_fields = (
        'order',
        'method',
        'status',
        'amount',
        'card_last4',
        'transaction_id',
        'paid_at',
        'created_at',
        'updated_at',
        'deleted_at',
    )

    def has_add_permission(self, request):
        return False
