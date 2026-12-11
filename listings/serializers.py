from django.db import transaction
from django.db.models import Max
from drf_spectacular.extensions import OpenApiSerializerFieldExtension
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from core.serializers import BaseModelSerializer, CloudinaryImageField
from listings.models import Category, Listing, ListingImage
from users.models import User
from users.serializers import PublicProfileSerializer

MAX_LISTING_IMAGES = 5
EDITABLE_STATUS_CHOICES = (
    (Listing.Status.ACTIVE, Listing.Status.ACTIVE.label),
    (Listing.Status.HIDDEN, Listing.Status.HIDDEN.label),
)


class ListingStatusField(serializers.ChoiceField):
    def __init__(self, **kwargs):
        super().__init__(choices=EDITABLE_STATUS_CHOICES, **kwargs)


class ListingStatusFieldExtension(OpenApiSerializerFieldExtension):
    target_class = ListingStatusField

    def map_serializer_field(self, auto_schema, direction):
        choices = (
            Listing.Status.choices
            if direction == 'response'
            else EDITABLE_STATUS_CHOICES
        )
        return auto_schema._map_serializer_field(
            serializers.ChoiceField(choices=choices), direction
        )


class CategorySerializer(BaseModelSerializer):
    class Meta:
        model = Category
        fields = ('name', 'slug')


class ListingSellerSerializer(BaseModelSerializer):
    avatar = CloudinaryImageField(read_only=True)

    class Meta:
        model = User
        fields = ('username', 'avatar')


class ListingImageSerializer(BaseModelSerializer):
    image = CloudinaryImageField()

    class Meta:
        model = ListingImage
        fields = ('id', 'image', 'position')
        extra_kwargs = {'position': {'required': False, 'min_value': 0}}

    def create(self, validated_data):
        with transaction.atomic():
            return self.create_locked(validated_data)

    def create_locked(self, validated_data):
        listing = Listing.objects.select_for_update().get(
            pk=validated_data['listing'].pk
        )
        if listing.images.count() >= MAX_LISTING_IMAGES:
            raise serializers.ValidationError(
                {
                    'image': [
                        f'A listing can have at most {MAX_LISTING_IMAGES} '
                        'images.'
                    ]
                }
            )
        if 'position' not in validated_data:
            last_position = listing.images.aggregate(Max('position'))[
                'position__max'
            ]
            validated_data['position'] = (
                0 if last_position is None else last_position + 1
            )
        return super().create(validated_data)


class ListingImagePositionSerializer(ListingImageSerializer):
    image = CloudinaryImageField(read_only=True)

    class Meta(ListingImageSerializer.Meta):
        extra_kwargs = {'position': {'min_value': 0}}


class ListingSummarySerializer(BaseModelSerializer):
    cover_image = serializers.SerializerMethodField()

    class Meta:
        model = Listing
        fields = ('id', 'title', 'price', 'status', 'cover_image')
        read_only_fields = fields

    @extend_schema_field(OpenApiTypes.URI)
    def get_cover_image(self, listing):
        images = listing.ordered_images
        return images[0].image.url if images else None


class ListingListSerializer(BaseModelSerializer):
    category = serializers.SlugRelatedField(slug_field='slug', read_only=True)
    seller = ListingSellerSerializer(read_only=True)
    cover_image = serializers.SerializerMethodField()

    class Meta:
        model = Listing
        fields = (
            'id',
            'title',
            'price',
            'city',
            'condition',
            'status',
            'category',
            'seller',
            'cover_image',
            'created_at',
        )

    @extend_schema_field(OpenApiTypes.URI)
    def get_cover_image(self, listing):
        images = listing.ordered_images
        return images[0].image.url if images else None


class ListingDetailSerializer(ListingListSerializer):
    seller = PublicProfileSerializer(read_only=True)
    images = ListingImageSerializer(
        source='ordered_images', many=True, read_only=True
    )

    class Meta(ListingListSerializer.Meta):
        fields = (
            *ListingListSerializer.Meta.fields,
            'description',
            'quantity',
            'images',
        )


class MyListingSerializer(BaseModelSerializer):
    category = serializers.SlugRelatedField(
        slug_field='slug', queryset=Category.objects.all()
    )
    status = ListingStatusField(required=False)
    images = ListingImageSerializer(
        source='ordered_images', many=True, read_only=True
    )

    class Meta:
        model = Listing
        fields = (
            'id',
            'title',
            'description',
            'price',
            'quantity',
            'condition',
            'city',
            'category',
            'status',
            'images',
            'created_at',
            'updated_at',
        )
        read_only_fields = ('created_at', 'updated_at')

    def validate_price(self, value):
        if value <= 0:
            raise serializers.ValidationError('Price must be greater than 0.')
        return value

    def validate_quantity(self, value):
        if self.instance is None and value < 1:
            raise serializers.ValidationError('Quantity must be at least 1.')
        return value

    def create(self, validated_data):
        listing = super().create(validated_data)
        listing.ordered_images = []
        return listing
