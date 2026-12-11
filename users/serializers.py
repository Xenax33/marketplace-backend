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

from core.serializers import BaseModelSerializer, CloudinaryImageField
from users import services
from users.models import Address, User

RESERVED_USERNAMES = {'me'}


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
    phone_number = PhoneNumberField()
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
        try:
            ensure_username_available(
                attrs['username'], phone_number=attrs['phone_number']
            )
        except serializers.ValidationError as error:
            raise serializers.ValidationError(
                {'username': error.detail}
            ) from error

        candidate = User(
            phone_number=attrs['phone_number'], username=attrs['username']
        )
        try:
            validate_password(attrs['password'], user=candidate)
        except DjangoValidationError as error:
            raise serializers.ValidationError(
                {'password': list(error.messages)}
            ) from error
        return attrs

    def create(self, validated_data):
        return services.register_user(**validated_data)


class PhoneNumberSerializer(serializers.Serializer):
    phone_number = PhoneNumberField()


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


class OTPVerifySerializer(PhoneNumberSerializer):
    otp = serializers.CharField(
        min_length=settings.OTP_LENGTH,
        max_length=settings.OTP_LENGTH,
        validators=[RegexValidator(r'^\d+$', 'Enter digits only.')],
    )


class DetailSerializer(serializers.Serializer):
    detail = serializers.CharField(read_only=True)


class TokenPairSerializer(serializers.Serializer):
    refresh = serializers.CharField(read_only=True)
    access = serializers.CharField(read_only=True)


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
    phone_number = PhoneNumberField()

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


class ActiveUserTokenRefreshSerializer(TokenRefreshSerializer):
    def validate(self, attrs):
        try:
            return super().validate(attrs)
        except User.DoesNotExist as error:
            raise AuthenticationFailed(
                'User not found.', code='user_not_found'
            ) from error
