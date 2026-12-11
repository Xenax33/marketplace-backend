from django.utils import timezone
from rest_framework import serializers

from core.serializers import BaseModelSerializer
from notifications.models import Notification


class NotificationSerializer(BaseModelSerializer):
    is_read = serializers.BooleanField()

    class Meta:
        model = Notification
        fields = (
            'id',
            'notification_type',
            'message',
            'order',
            'conversation',
            'is_read',
            'created_at',
        )
        read_only_fields = (
            'id',
            'notification_type',
            'message',
            'order',
            'conversation',
            'created_at',
        )

    def validate(self, attrs):
        if 'is_read' not in attrs:
            raise serializers.ValidationError(
                {'is_read': ['This field is required.']}
            )
        return attrs

    def update(self, instance, validated_data):
        instance.read_at = (
            timezone.now() if validated_data['is_read'] else None
        )
        instance.save(update_fields=['read_at', 'updated_at'])
        return instance


class UnreadCountSerializer(serializers.Serializer):
    unread_count = serializers.IntegerField(read_only=True)


class MarkAllReadSerializer(serializers.Serializer):
    marked_read = serializers.IntegerField(read_only=True)
