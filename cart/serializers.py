from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from cart.models import CartItem
from core.serializers import BaseModelSerializer
from listings.models import Listing
from listings.serializers import ListingSellerSerializer

MONEY_FIELD_KWARGS = {'max_digits': 12, 'decimal_places': 2, 'read_only': True}


class CartListingSerializer(BaseModelSerializer):
    available_quantity = serializers.IntegerField(source='quantity')
    cover_image = serializers.SerializerMethodField()

    class Meta:
        model = Listing
        fields = (
            'id',
            'title',
            'price',
            'status',
            'available_quantity',
            'cover_image',
        )
        read_only_fields = fields

    @extend_schema_field(OpenApiTypes.URI)
    def get_cover_image(self, listing):
        images = listing.ordered_images
        return images[0].image.url if images else None


class CartItemSerializer(BaseModelSerializer):
    listing = CartListingSerializer(read_only=True)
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
            'listing',
            'quantity',
            'subtotal',
            'is_available',
            'unavailable_reason',
        )

    def validate_quantity(self, value):
        available = self.instance.listing.quantity
        if value > available:
            raise serializers.ValidationError(f'Only {available} available.')
        return value


class CartItemCreateSerializer(BaseModelSerializer):
    listing = serializers.PrimaryKeyRelatedField(
        queryset=Listing.objects.public()
    )
    quantity = serializers.IntegerField(min_value=1, default=1)

    class Meta:
        model = CartItem
        fields = ('id', 'listing', 'quantity')

    def validate(self, attrs):
        listing = attrs['listing']
        user = self.context['request'].user
        if listing.seller_id == user.pk:
            raise serializers.ValidationError(
                {'listing': ["You can't add your own listing to your cart."]}
            )
        if listing.status != Listing.Status.ACTIVE:
            raise serializers.ValidationError(
                {'listing': ['This listing is not available.']}
            )

        existing = CartItem.objects.filter(
            user_id=user.pk, listing_id=listing.pk
        ).first()
        in_cart = existing.quantity if existing else 0
        if in_cart + attrs['quantity'] > listing.quantity:
            raise serializers.ValidationError(
                {
                    'quantity': [
                        f'Only {listing.quantity} available '
                        f'({in_cart} already in your cart).'
                    ]
                }
            )
        attrs['existing_item'] = existing
        return attrs

    def create(self, validated_data):
        existing = validated_data.pop('existing_item')
        if existing is None:
            return super().create(validated_data)
        existing.quantity += validated_data['quantity']
        existing.save(update_fields=['quantity', 'updated_at'])
        return existing


class SellerCartSerializer(serializers.Serializer):
    seller = ListingSellerSerializer(read_only=True)
    items = CartItemSerializer(many=True, read_only=True)
    subtotal = serializers.DecimalField(**MONEY_FIELD_KWARGS)


class CartSerializer(serializers.Serializer):
    sellers = SellerCartSerializer(many=True, read_only=True)
    total = serializers.DecimalField(**MONEY_FIELD_KWARGS)
    item_count = serializers.IntegerField(read_only=True)
