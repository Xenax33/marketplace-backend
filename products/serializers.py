from django.db import transaction
from django.db.models import Max
from drf_spectacular.extensions import OpenApiSerializerFieldExtension
from rest_framework import serializers

from core.serializers import BaseModelSerializer
from core.validators import validate_image
from products.models import Category, Product, ProductImage
from products.services import upload_product_image
from users.models import User
from users.serializers import PublicProfileSerializer

MAX_PRODUCT_IMAGES = 5
EDITABLE_STATUS_CHOICES = (
    (Product.Status.ACTIVE, Product.Status.ACTIVE.label),
    (Product.Status.HIDDEN, Product.Status.HIDDEN.label),
)


class CoverImageField(serializers.ImageField):
    def __init__(self, **kwargs):
        super().__init__(read_only=True, allow_null=True, source='*', **kwargs)

    def get_attribute(self, product):
        images = product.ordered_images
        return images[0].image if images else None


class ProductStatusField(serializers.ChoiceField):
    def __init__(self, **kwargs):
        super().__init__(choices=EDITABLE_STATUS_CHOICES, **kwargs)


class ProductStatusFieldExtension(OpenApiSerializerFieldExtension):
    target_class = ProductStatusField

    def map_serializer_field(self, auto_schema, direction):
        choices = (
            Product.Status.choices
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


class ProductSellerSerializer(BaseModelSerializer):
    avatar = serializers.ImageField(read_only=True)

    class Meta:
        model = User
        fields = ('username', 'avatar')


class ProductImageSerializer(BaseModelSerializer):
    image = serializers.ImageField(validators=[validate_image])

    class Meta:
        model = ProductImage
        fields = ('id', 'image', 'position')
        extra_kwargs = {'position': {'required': False, 'min_value': 0}}

    def create(self, validated_data):
        ensure_room_for_image(validated_data['product'])
        validated_data['image'] = upload_product_image(validated_data['image'])
        with transaction.atomic():
            return self.create_locked(validated_data)

    def create_locked(self, validated_data):
        product = Product.objects.select_for_update().get(
            pk=validated_data['product'].pk
        )
        ensure_room_for_image(product)
        if 'position' not in validated_data:
            last_position = product.images.aggregate(Max('position'))[
                'position__max'
            ]
            validated_data['position'] = (
                0 if last_position is None else last_position + 1
            )
        return super().create(validated_data)


def ensure_room_for_image(product):
    if product.images.count() >= MAX_PRODUCT_IMAGES:
        raise serializers.ValidationError(
            {
                'image': [
                    f'A product can have at most {MAX_PRODUCT_IMAGES} images.'
                ]
            }
        )


class ProductImagePositionSerializer(ProductImageSerializer):
    image = serializers.ImageField(read_only=True)

    class Meta(ProductImageSerializer.Meta):
        extra_kwargs = {'position': {'min_value': 0}}


class ProductSummarySerializer(BaseModelSerializer):
    cover_image = CoverImageField()

    class Meta:
        model = Product
        fields = ('id', 'title', 'price', 'status', 'cover_image')
        read_only_fields = fields


class ProductListSerializer(BaseModelSerializer):
    category = serializers.SlugRelatedField(slug_field='slug', read_only=True)
    seller = ProductSellerSerializer(read_only=True)
    cover_image = CoverImageField()

    class Meta:
        model = Product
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


class ProductDetailSerializer(ProductListSerializer):
    seller = PublicProfileSerializer(read_only=True)
    images = ProductImageSerializer(
        source='ordered_images', many=True, read_only=True
    )

    class Meta(ProductListSerializer.Meta):
        fields = (
            *ProductListSerializer.Meta.fields,
            'description',
            'quantity',
            'images',
        )


class MyProductSerializer(BaseModelSerializer):
    category = serializers.SlugRelatedField(
        slug_field='slug', queryset=Category.objects.all()
    )
    status = ProductStatusField(required=False)
    images = ProductImageSerializer(
        source='ordered_images', many=True, read_only=True
    )

    class Meta:
        model = Product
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
        product = super().create(validated_data)
        product.ordered_images = []
        return product
