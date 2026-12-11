from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from core.serializers import BaseModelSerializer
from listings.serializers import ListingSellerSerializer
from orders import services
from orders.models import Order, OrderItem, OrderStatusHistory
from payments.models import Payment
from payments.serializers import CardSerializer, PaymentSerializer
from reviews.serializers import OrderReviewSerializer
from users.models import Address


class OwnAddressField(serializers.PrimaryKeyRelatedField):
    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .filter(user_id=self.context['request'].user.pk)
        )


class CheckoutSerializer(serializers.Serializer):
    address = OwnAddressField(queryset=Address.objects.all())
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
            'listing',
            'listing_title',
            'unit_price',
            'quantity',
            'subtotal',
        )
        read_only_fields = fields


class OrderStatusHistorySerializer(BaseModelSerializer):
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
    buyer = ListingSellerSerializer(read_only=True)
    seller = ListingSellerSerializer(read_only=True)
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
        return services.change_status(
            order_id=instance.pk,
            new_status=validated_data['status'],
            changed_by=self.context['request'].user,
            transitions=self.status_transitions,
        )


class SellerOrderSerializer(OrderStatusUpdateSerializer):
    status_transitions = Order.SELLER_TRANSITIONS


class BuyerOrderSerializer(OrderStatusUpdateSerializer):
    status_transitions = Order.BUYER_TRANSITIONS
