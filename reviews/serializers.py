from rest_framework import serializers

from core.serializers import BaseModelSerializer
from listings.serializers import ListingSellerSerializer
from reviews import services
from reviews.models import Review

MAX_COMMENT_LENGTH = 1000


class ReviewSerializer(BaseModelSerializer):
    rating = serializers.IntegerField(min_value=1, max_value=5)
    comment = serializers.CharField(max_length=MAX_COMMENT_LENGTH)
    buyer = ListingSellerSerializer(source='order.buyer', read_only=True)

    class Meta:
        model = Review
        fields = ('id', 'rating', 'comment', 'buyer', 'created_at')
        read_only_fields = ('id', 'created_at')

    def create(self, validated_data):
        return services.create_review(
            order=validated_data['order'],
            rating=validated_data['rating'],
            comment=validated_data['comment'],
        )


class OrderReviewSerializer(BaseModelSerializer):
    class Meta:
        model = Review
        fields = ('id', 'rating', 'comment', 'created_at')
        read_only_fields = fields
