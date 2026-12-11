from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from chat import services
from chat.models import Conversation, Message
from core.serializers import BaseModelSerializer
from listings.models import Listing
from listings.serializers import (
    ListingSellerSerializer,
    ListingSummarySerializer,
)

MAX_MESSAGE_LENGTH = 2000


class LastMessageSerializer(serializers.Serializer):
    body = serializers.CharField()
    is_mine = serializers.BooleanField()
    created_at = serializers.DateTimeField()


class ConversationSerializer(BaseModelSerializer):
    listing = ListingSummarySerializer(read_only=True)
    buyer = ListingSellerSerializer(read_only=True)
    seller = ListingSellerSerializer(source='listing.seller', read_only=True)
    last_message = serializers.SerializerMethodField()
    unread_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Conversation
        fields = (
            'id',
            'listing',
            'buyer',
            'seller',
            'last_message',
            'unread_count',
        )
        read_only_fields = fields

    @extend_schema_field(LastMessageSerializer)
    def get_last_message(self, conversation):
        return LastMessageSerializer(
            {
                'body': conversation.last_message_body,
                'is_mine': conversation.last_message_sender_id
                == self.context['request'].user.pk,
                'created_at': conversation.last_message_at,
            }
        ).data


class ConversationStartSerializer(serializers.Serializer):
    listing = serializers.PrimaryKeyRelatedField(
        queryset=Listing.objects.viewable(), write_only=True
    )
    body = serializers.CharField(
        max_length=MAX_MESSAGE_LENGTH, write_only=True
    )

    def validate_listing(self, listing):
        if listing.seller_id == self.context['request'].user.pk:
            raise serializers.ValidationError(
                "You can't start a chat about your own listing."
            )
        return listing

    def create(self, validated_data):
        user = self.context['request'].user
        conversation = services.start_conversation(
            buyer=user,
            listing=validated_data['listing'],
            body=validated_data['body'],
        )
        return Conversation.objects.with_inbox_details(user.pk).get(
            pk=conversation.pk
        )

    def to_representation(self, instance):
        return ConversationSerializer(instance, context=self.context).data


class MessageSerializer(BaseModelSerializer):
    body = serializers.CharField(max_length=MAX_MESSAGE_LENGTH)
    is_mine = serializers.SerializerMethodField()
    is_read = serializers.BooleanField(read_only=True)

    class Meta:
        model = Message
        fields = ('id', 'body', 'is_mine', 'is_read', 'created_at')
        read_only_fields = ('id', 'created_at')

    def get_is_mine(self, message) -> bool:
        return message.sender_id == self.context['request'].user.pk

    def create(self, validated_data):
        return services.send_message(
            conversation=validated_data['conversation'],
            sender=validated_data['sender'],
            body=validated_data['body'],
        )


class MarkReadSerializer(serializers.Serializer):
    marked_read = serializers.IntegerField(read_only=True)
