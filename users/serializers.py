import re
from copy import copy

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import RegexValidator
from django.db import transaction
from django_countries.serializers import CountryFieldMixin
from drf_spectacular.utils import extend_schema_field
from phonenumber_field.serializerfields import PhoneNumberField
from rest_framework import serializers
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from core.serializers import BaseModelSerializer
from core.validators import validate_image
from users.constants import RESERVED_EMAIL_DOMAIN
from users.managers import INVALID_OTP_MESSAGE
from users.models import OTP, Address, User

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


class NormalizedEmailField(serializers.EmailField):
    def to_internal_value(self, data):
        return super().to_internal_value(data).lower()


class SignupSerializer(BaseModelSerializer):
    email = NormalizedEmailField()
    password = serializers.CharField(
        write_only=True, style={'input_type': 'password'}
    )

    class Meta:
        model = User
        fields = ('email', 'username', 'password')
        extra_kwargs = {
            'username': {'validators': [UnicodeUsernameValidator()]},
        }

    def validate_email(self, value):
        if value.endswith(f'@{RESERVED_EMAIL_DOMAIN}'):
            raise serializers.ValidationError(
                'This email domain is reserved and cannot be used.'
            )
        user = User.all_objects.filter(email=value).first()
        if user is None:
            return value
        if user.email_verified_at is not None or user.is_staff:
            raise serializers.ValidationError(
                'An account with this email already exists. Please log in.'
            )
        if not user.is_active:
            raise serializers.ValidationError('This account is disabled.')
        return value

    def validate(self, attrs):
        user = User.all_objects.filter(email=attrs['email']).first() or User(
            email=attrs['email']
        )
        user.username = attrs['username']
        user.clean()
        user.validate_unique(exclude={'email'})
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
            OTP.objects.issue(validated_data['email'], OTP.Purpose.SIGNUP)
        return user


class EmailSerializer(serializers.Serializer):
    email = NormalizedEmailField()


class LoginSerializer(EmailSerializer):
    def validate_email(self, value):
        user = User.all_objects.filter(
            email=value, email_verified_at__isnull=False
        ).first()
        if user is None:
            raise serializers.ValidationError(
                'No account found with this email. Please sign up.'
            )
        if not user.is_active:
            raise serializers.ValidationError('This account is disabled.')
        return value


class OTPVerifySerializer(serializers.Serializer):
    purpose = None
    email = NormalizedEmailField(write_only=True)
    otp = serializers.CharField(
        write_only=True,
        min_length=settings.OTP_LENGTH,
        max_length=settings.OTP_LENGTH,
        validators=[RegexValidator(r'^\d+$', 'Enter digits only.')],
    )
    refresh = serializers.CharField(read_only=True)
    access = serializers.CharField(read_only=True)

    def validate(self, attrs):
        OTP.objects.verify(attrs['email'], self.purpose, attrs['otp'])
        user = self.get_user(attrs['email'])
        if user is None:
            raise serializers.ValidationError({'otp': [INVALID_OTP_MESSAGE]})
        self.log_in(user)
        refresh = RefreshToken.for_user(user)
        return {'refresh': str(refresh), 'access': str(refresh.access_token)}

    def get_user(self, email):
        raise NotImplementedError

    def log_in(self, user):
        raise NotImplementedError


class SignupVerifySerializer(OTPVerifySerializer):
    purpose = OTP.Purpose.SIGNUP

    def get_user(self, email):
        return User.all_objects.filter(
            email=email,
            email_verified_at__isnull=True,
            is_active=True,
        ).first()

    def log_in(self, user):
        user.mark_email_verified()


class LoginVerifySerializer(OTPVerifySerializer):
    purpose = OTP.Purpose.LOGIN

    def get_user(self, email):
        return User.all_objects.filter(
            email=email,
            email_verified_at__isnull=False,
            is_active=True,
        ).first()

    def log_in(self, user):
        user.record_login()


class DetailSerializer(serializers.Serializer):
    detail = serializers.CharField(read_only=True)


class MeSerializer(BaseModelSerializer):
    phone_number = StrictPhoneNumberField(required=False, allow_blank=True)
    avatar = serializers.ImageField(
        required=False, allow_null=True, validators=[validate_image]
    )

    class Meta:
        model = User
        fields = (
            'email',
            'username',
            'phone_number',
            'first_name',
            'last_name',
            'bio',
            'avatar',
            'date_joined',
        )
        read_only_fields = ('email', 'date_joined')
        extra_kwargs = {
            'username': {'validators': [UnicodeUsernameValidator()]},
        }

    def validate(self, attrs):
        if 'username' in attrs:
            user = copy(self.instance)
            user.username = attrs['username']
            user.clean()
            user.validate_unique(exclude={'email'})
        return attrs


class PublicProfileSerializer(BaseModelSerializer):
    avatar = serializers.ImageField(read_only=True)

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


class RatingSerializer(serializers.Serializer):
    average = serializers.FloatField(allow_null=True)
    count = serializers.IntegerField()


class PublicProfileWithRatingSerializer(PublicProfileSerializer):
    rating = serializers.SerializerMethodField()

    class Meta(PublicProfileSerializer.Meta):
        fields = (*PublicProfileSerializer.Meta.fields, 'rating')
        read_only_fields = fields

    @extend_schema_field(RatingSerializer)
    def get_rating(self, user):
        average = user.rating_average
        return RatingSerializer(
            {
                'average': None if average is None else round(average, 1),
                'count': user.rating_count,
            }
        ).data


class AddressSerializer(CountryFieldMixin, BaseModelSerializer):
    phone_number = StrictPhoneNumberField()

    class Meta:
        model = Address
        fields = (
            'full_name',
            'phone_number',
            'line1',
            'line2',
            'city',
            'state',
            'postal_code',
            'country',
        )

    def create(self, validated_data):
        return Address.objects.create_for_user(**validated_data)


class ActiveUserTokenRefreshSerializer(TokenRefreshSerializer):
    def validate(self, attrs):
        try:
            return super().validate(attrs)
        except User.DoesNotExist as error:
            raise AuthenticationFailed(
                'User not found.', code='user_not_found'
            ) from error
