from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from core.serializers import BaseModelSerializer
from orders.models import Order, OrderItem, OrderStatusHistory
from payments.models import Payment
from payments.serializers import CardSerializer, PaymentSerializer
from products.serializers import ProductSellerSerializer
from reviews.serializers import OrderReviewSerializer


class CheckoutSerializer(serializers.Serializer):
    payment_method = serializers.ChoiceField(choices=Payment.Method.choices)
    card = CardSerializer(required=False)
    expected_total = serializers.DecimalField(max_digits=12, decimal_places=2)

    def validate(self, attrs):
        is_card = attrs['payment_method'] == Payment.Method.CARD
        if is_card and 'card' not in attrs:
            raise serializers.ValidationError(
                {'card': ['Card details are required for card payments.']}
            )
        return attrs


class OrderItemSerializer(BaseModelSerializer):
    subtotal = serializers.DecimalField(
        max_digits=12, decimal_places=2, read_only=True
    )

    class Meta:
        model = OrderItem
        fields = (
            'id',
            'product',
            'product_title',
            'unit_price',
            'quantity',
            'subtotal',
        )
        read_only_fields = fields


class OrderStatusHistorySerializer(BaseModelSerializer):
    from_status = serializers.ChoiceField(
        choices=Order.Status.choices, allow_blank=True, read_only=True
    )
    changed_by = serializers.SlugRelatedField(
        slug_field='username', read_only=True
    )

    class Meta:
        model = OrderStatusHistory
        fields = ('from_status', 'to_status', 'changed_by', 'created_at')
        read_only_fields = fields


class ShippingAddressSerializer(serializers.Serializer):
    full_name = serializers.CharField(source='shipping_full_name')
    phone_number = serializers.CharField(source='shipping_phone_number')
    line1 = serializers.CharField(source='shipping_line1')
    line2 = serializers.CharField(source='shipping_line2')
    city = serializers.CharField(source='shipping_city')
    state = serializers.CharField(source='shipping_state')
    postal_code = serializers.CharField(source='shipping_postal_code')
    country = serializers.CharField(source='shipping_country.code')


class OrderListSerializer(BaseModelSerializer):
    buyer = ProductSellerSerializer(read_only=True)
    seller = ProductSellerSerializer(read_only=True)
    items = OrderItemSerializer(many=True, read_only=True)

    class Meta:
        model = Order
        fields = (
            'id',
            'status',
            'total_amount',
            'buyer',
            'seller',
            'items',
            'created_at',
        )
        read_only_fields = fields


class OrderDetailSerializer(OrderListSerializer):
    shipping_address = ShippingAddressSerializer(source='*', read_only=True)
    payment = serializers.SerializerMethodField()
    status_history = OrderStatusHistorySerializer(many=True, read_only=True)
    review = serializers.SerializerMethodField()

    class Meta(OrderListSerializer.Meta):
        fields = (
            *OrderListSerializer.Meta.fields,
            'shipping_address',
            'payment',
            'status_history',
            'review',
        )
        read_only_fields = fields

    @extend_schema_field(PaymentSerializer)
    def get_payment(self, order):
        return PaymentSerializer(order.payments.all()[0]).data

    @extend_schema_field(OrderReviewSerializer(allow_null=True))
    def get_review(self, order):
        reviews = order.reviews.all()
        return OrderReviewSerializer(reviews[0]).data if reviews else None


class CheckoutResponseSerializer(serializers.Serializer):
    orders = OrderDetailSerializer(many=True, read_only=True)


class OrderStatusUpdateSerializer(OrderDetailSerializer):
    status = serializers.ChoiceField(choices=Order.Status.choices)
    status_transitions = {}

    def validate(self, attrs):
        if 'status' not in attrs:
            raise serializers.ValidationError(
                {'status': ['This field is required.']}
            )
        return attrs

    def update(self, instance, validated_data):
        instance.change_status(
            validated_data['status'],
            changed_by=self.context['request'].user,
            transitions=self.status_transitions,
        )
        return Order.objects.for_detail().get(pk=instance.pk)


class SellerOrderSerializer(OrderStatusUpdateSerializer):
    status_transitions = Order.SELLER_TRANSITIONS


class BuyerOrderSerializer(OrderStatusUpdateSerializer):
    status_transitions = Order.BUYER_TRANSITIONS
