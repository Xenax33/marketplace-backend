from rest_framework import serializers

from cart.models import CartItem
from core.serializers import BaseModelSerializer
from products.models import Product
from products.serializers import CoverImageField, ProductSellerSerializer

MONEY_FIELD_KWARGS = {'max_digits': 12, 'decimal_places': 2, 'read_only': True}


class CartProductSerializer(BaseModelSerializer):
    available_quantity = serializers.IntegerField(source='quantity')
    cover_image = CoverImageField()

    class Meta:
        model = Product
        fields = (
            'id',
            'title',
            'price',
            'status',
            'available_quantity',
            'cover_image',
        )
        read_only_fields = fields


class CartItemSerializer(BaseModelSerializer):
    product = CartProductSerializer(read_only=True)
    quantity = serializers.IntegerField(min_value=1)
    subtotal = serializers.DecimalField(**MONEY_FIELD_KWARGS)
    is_available = serializers.BooleanField(read_only=True)
    unavailable_reason = serializers.ChoiceField(
        choices=CartItem.UnavailableReason.choices,
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = CartItem
        fields = (
            'id',
            'product',
            'quantity',
            'subtotal',
            'is_available',
            'unavailable_reason',
        )

    def validate_quantity(self, value):
        available = self.instance.product.quantity
        if value > available:
            raise serializers.ValidationError(f'Only {available} available.')
        return value


class CartItemCreateSerializer(BaseModelSerializer):
    product = serializers.PrimaryKeyRelatedField(
        queryset=Product.objects.public()
    )
    quantity = serializers.IntegerField(min_value=1, default=1)

    class Meta:
        model = CartItem
        fields = ('id', 'product', 'quantity')

    def validate(self, attrs):
        product = attrs['product']
        user = self.context['request'].user
        if product.seller_id == user.pk:
            raise serializers.ValidationError(
                {'product': ["You can't add your own product to your cart."]}
            )
        if product.status != Product.Status.ACTIVE:
            raise serializers.ValidationError(
                {'product': ['This product is not available.']}
            )
        return attrs

    def create(self, validated_data):
        return CartItem.objects.add(
            user=validated_data['user'],
            product=validated_data['product'],
            quantity=validated_data['quantity'],
        )


class SellerCartSerializer(serializers.Serializer):
    seller = ProductSellerSerializer(read_only=True)
    items = CartItemSerializer(many=True, read_only=True)
    subtotal = serializers.DecimalField(**MONEY_FIELD_KWARGS)


class CartSerializer(serializers.Serializer):
    sellers = SellerCartSerializer(many=True, read_only=True)
    total = serializers.DecimalField(**MONEY_FIELD_KWARGS)
    item_count = serializers.IntegerField(read_only=True)
