from django.contrib import admin

from core.admin import SoftDeleteAdminMixin
from orders.models import Order, OrderItem, OrderStatusHistory
from payments.models import Payment


class ReadOnlyInline(admin.TabularInline):
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class OrderItemInline(ReadOnlyInline):
    model = OrderItem
    fields = ('product', 'product_title', 'unit_price', 'quantity')


class PaymentInline(ReadOnlyInline):
    model = Payment
    fields = ('method', 'status', 'amount', 'card_last4', 'paid_at')


class OrderStatusHistoryInline(ReadOnlyInline):
    model = OrderStatusHistory
    fields = ('from_status', 'to_status', 'changed_by', 'created_at')
    readonly_fields = ('created_at',)
    ordering = ('created_at',)


@admin.register(Order)
class OrderAdmin(SoftDeleteAdminMixin, admin.ModelAdmin):
    list_display = (
        'id',
        'buyer',
        'seller',
        'status',
        'total_amount',
        'created_at',
        'is_deleted',
    )
    list_filter = ('status',)
    list_select_related = ('buyer', 'seller')
    search_fields = ('=id', 'buyer__username', 'seller__username')
    ordering = ('-created_at',)
    readonly_fields = (
        'buyer',
        'seller',
        'status',
        'total_amount',
        'shipping_full_name',
        'shipping_phone_number',
        'shipping_line1',
        'shipping_line2',
        'shipping_city',
        'shipping_state',
        'shipping_postal_code',
        'shipping_country',
        'created_at',
        'updated_at',
        'deleted_at',
    )
    inlines = (OrderItemInline, PaymentInline, OrderStatusHistoryInline)

    def has_add_permission(self, request):
        return False


@admin.register(OrderItem)
class OrderItemAdmin(SoftDeleteAdminMixin, admin.ModelAdmin):
    list_display = (
        'id',
        'order',
        'product_title',
        'unit_price',
        'quantity',
    )
    list_select_related = ('order',)
    search_fields = ('product_title', '=order__id')
    ordering = ('-created_at',)
    readonly_fields = (
        'order',
        'product',
        'product_title',
        'unit_price',
        'quantity',
        'created_at',
        'updated_at',
        'deleted_at',
    )

    def has_add_permission(self, request):
        return False


@admin.register(OrderStatusHistory)
class OrderStatusHistoryAdmin(SoftDeleteAdminMixin, admin.ModelAdmin):
    list_display = ('order', 'from_status', 'to_status', 'changed_by')
    list_filter = ('to_status',)
    list_select_related = ('order', 'changed_by')
    ordering = ('-created_at',)
    readonly_fields = (
        'order',
        'from_status',
        'to_status',
        'changed_by',
        'created_at',
        'updated_at',
        'deleted_at',
    )

    def has_add_permission(self, request):
        return False
