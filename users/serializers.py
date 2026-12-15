import re

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import RegexValidator
from django.db import transaction
from django_countries.serializers import CountryFieldMixin
from phonenumber_field.serializerfields import PhoneNumberField
from rest_framework import serializers
from rest_framework_simplejwt.tokens import RefreshToken

from core.serializers import BaseModelSerializer, CloudinaryImageField
from users import services
from users.managers import INVALID_OTP_MESSAGE
from users.models import OTP, Address, User

RESERVED_USERNAMES = {'me'}
PHONE_NUMBER_INPUT = re.compile(r'\+[\d\s().\-/]+')


class StrictPhoneNumberField(PhoneNumberField):
    default_error_messages = {
        'invalid_characters': (
            'Enter the number as + and the country code followed by digits, '
            'e.g. +14155550123.'
        ),
    }

    def to_internal_value(self, data):
        if not PHONE_NUMBER_INPUT.fullmatch(str(data).strip()):
            self.fail('invalid_characters')
        return super().to_internal_value(data)


def ensure_username_available(username, **exclude):
    if username.lower() in RESERVED_USERNAMES:
        raise serializers.ValidationError('This username is reserved.')
    username_taken = (
        User.all_objects.filter(username__iexact=username)
        .exclude(**exclude)
        .exists()
    )
    if username_taken:
        raise serializers.ValidationError('This username is already taken.')


class SignupSerializer(BaseModelSerializer):
    phone_number = StrictPhoneNumberField()
    password = serializers.CharField(
        write_only=True, style={'input_type': 'password'}
    )

    class Meta:
        model = User
        fields = ('phone_number', 'username', 'password')
        extra_kwargs = {
            'username': {'validators': [UnicodeUsernameValidator()]},
        }

    def validate_phone_number(self, value):
        user = User.all_objects.filter(phone_number=value).first()
        if user is None:
            return value
        if user.phone_verified_at is not None or user.is_staff:
            raise serializers.ValidationError(
                'An account with this phone number already exists. '
                'Please log in.'
            )
        if not user.is_active:
            raise serializers.ValidationError('This account is disabled.')
        return value

    def validate(self, attrs):
        user = User.all_objects.filter(
            phone_number=attrs['phone_number']
        ).first() or User(phone_number=attrs['phone_number'])
        user.username = attrs['username']
        user.validate_unique(exclude={'phone_number'})
        try:
            validate_password(attrs['password'], user=user)
        except DjangoValidationError as error:
            raise serializers.ValidationError(
                {'password': list(error.messages)}
            ) from error
        return attrs

    def create(self, validated_data):
        with transaction.atomic():
            user = User.objects.register(**validated_data)
            OTP.objects.issue(
                validated_data['phone_number'], OTP.Purpose.SIGNUP
            )
        return user


class PhoneNumberSerializer(serializers.Serializer):
    phone_number = StrictPhoneNumberField()


class LoginSerializer(PhoneNumberSerializer):
    def validate_phone_number(self, value):
        user = User.all_objects.filter(
            phone_number=value, phone_verified_at__isnull=False
        ).first()
        if user is None:
            raise serializers.ValidationError(
                'No account found with this phone number. Please sign up.'
            )
        if not user.is_active:
            raise serializers.ValidationError('This account is disabled.')
        return value


class OTPVerifySerializer(serializers.Serializer):
    purpose = None
    phone_number = StrictPhoneNumberField(write_only=True)
    otp = serializers.CharField(
        write_only=True,
        min_length=settings.OTP_LENGTH,
        max_length=settings.OTP_LENGTH,
        validators=[RegexValidator(r'^\d+$', 'Enter digits only.')],
    )
    refresh = serializers.CharField(read_only=True)
    access = serializers.CharField(read_only=True)

    def validate(self, attrs):
        OTP.objects.verify(attrs['phone_number'], self.purpose, attrs['otp'])
        user = self.get_user(attrs['phone_number'])
        if user is None:
            raise serializers.ValidationError({'otp': [INVALID_OTP_MESSAGE]})
        self.log_in(user)
        refresh = RefreshToken.for_user(user)
        return {'refresh': str(refresh), 'access': str(refresh.access_token)}

    def get_user(self, phone_number):
        raise NotImplementedError

    def log_in(self, user):
        raise NotImplementedError


class SignupVerifySerializer(OTPVerifySerializer):
    purpose = OTP.Purpose.SIGNUP

    def get_user(self, phone_number):
        return User.all_objects.filter(
            phone_number=phone_number,
            phone_verified_at__isnull=True,
            is_active=True,
        ).first()

    def log_in(self, user):
        user.mark_phone_verified()


class LoginVerifySerializer(OTPVerifySerializer):
    purpose = OTP.Purpose.LOGIN

    def get_user(self, phone_number):
        return User.all_objects.filter(
            phone_number=phone_number,
            phone_verified_at__isnull=False,
            is_active=True,
        ).first()

    def log_in(self, user):
        user.record_login()


class DetailSerializer(serializers.Serializer):
    detail = serializers.CharField(read_only=True)


class MyProfileSerializer(BaseModelSerializer):
    avatar = CloudinaryImageField(required=False, allow_null=True)

    class Meta:
        model = User
        fields = (
            'phone_number',
            'username',
            'first_name',
            'last_name',
            'email',
            'bio',
            'avatar',
            'date_joined',
        )
        read_only_fields = ('phone_number', 'date_joined')
        extra_kwargs = {
            'username': {'validators': [UnicodeUsernameValidator()]},
        }

    def validate_username(self, value):
        ensure_username_available(value, pk=self.instance.pk)
        return value


class PublicProfileSerializer(BaseModelSerializer):
    avatar = CloudinaryImageField(read_only=True)

    class Meta:
        model = User
        fields = (
            'username',
            'first_name',
            'last_name',
            'bio',
            'avatar',
            'date_joined',
        )
        read_only_fields = fields


class AddressSerializer(CountryFieldMixin, BaseModelSerializer):
    phone_number = StrictPhoneNumberField()

    class Meta:
        model = Address
        fields = (
            'id',
            'full_name',
            'phone_number',
            'line1',
            'line2',
            'city',
            'state',
            'postal_code',
            'country',
            'is_default',
        )

    def create(self, validated_data):
        user = validated_data['user']
        with transaction.atomic():
            services.lock_address_changes(user.pk)
            if not user.addresses.exists():
                validated_data['is_default'] = True
            if validated_data.get('is_default'):
                services.unset_default_addresses(user.pk)
            return super().create(validated_data)

    def update(self, instance, validated_data):
        with transaction.atomic():
            services.lock_address_changes(instance.user_id)
            if validated_data.get('is_default'):
                services.unset_default_addresses(
                    instance.user_id, exclude_pk=instance.pk
                )
            return super().update(instance, validated_data)
