from django.utils import timezone
from rest_framework import serializers

from core.serializers import BaseModelSerializer
from payments.models import Payment


class CardSerializer(serializers.Serializer):
    number = serializers.CharField(write_only=True)
    exp_month = serializers.IntegerField(
        min_value=1, max_value=12, write_only=True
    )
    exp_year = serializers.IntegerField(write_only=True)
    cvc = serializers.RegexField(
        r'^\d{3,4}$',
        write_only=True,
        error_messages={'invalid': 'Enter a 3 or 4 digit CVC.'},
    )

    def validate_number(self, value):
        digits = value.replace(' ', '').replace('-', '')
        if not digits.isdigit() or not 13 <= len(digits) <= 19:
            raise serializers.ValidationError('Enter a valid card number.')
        return digits

    def validate(self, attrs):
        today = timezone.now().date()
        if (attrs['exp_year'], attrs['exp_month']) < (today.year, today.month):
            raise serializers.ValidationError(
                {'exp_year': ['This card has expired.']}
            )
        return attrs


class PaymentSerializer(BaseModelSerializer):
    class Meta:
        model = Payment
        fields = (
            'method',
            'status',
            'amount',
            'card_last4',
            'transaction_id',
            'paid_at',
        )
        read_only_fields = fields
