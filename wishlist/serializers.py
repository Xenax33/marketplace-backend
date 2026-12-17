from rest_framework import serializers

from core.serializers import BaseModelSerializer
from products.models import Product
from products.serializers import (
    ProductSellerSerializer,
    ProductSummarySerializer,
)
from wishlist.models import WishlistItem


class WishlistProductSerializer(ProductSummarySerializer):
    seller = ProductSellerSerializer(read_only=True)

    class Meta(ProductSummarySerializer.Meta):
        fields = (*ProductSummarySerializer.Meta.fields, 'seller')
        read_only_fields = fields


class WishlistItemSerializer(BaseModelSerializer):
    product = WishlistProductSerializer(read_only=True)
    is_available = serializers.BooleanField(read_only=True)
    unavailable_reason = serializers.ChoiceField(
        choices=WishlistItem.UnavailableReason.choices,
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = WishlistItem
        fields = (
            'product',
            'is_available',
            'unavailable_reason',
            'created_at',
        )
        read_only_fields = fields


class WishlistItemCreateSerializer(serializers.Serializer):
    product = serializers.PrimaryKeyRelatedField(
        queryset=Product.objects.viewable(), write_only=True
    )

    def validate_product(self, product):
        if product.seller_id == self.context['request'].user.pk:
            raise serializers.ValidationError(
                "You can't add your own product to your wishlist."
            )
        return product

    def create(self, validated_data):
        item = WishlistItem.objects.add(
            user=self.context['request'].user,
            product=validated_data['product'],
        )
        return WishlistItem.objects.with_product_details().get(pk=item.pk)

    def to_representation(self, instance):
        return WishlistItemSerializer(instance, context=self.context).data
