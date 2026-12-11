import secrets

from django.conf import settings
from django.contrib.auth.models import AbstractUser, update_last_login
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from django_countries.fields import CountryField
from phonenumber_field.modelfields import PhoneNumberField
from rest_framework_simplejwt.token_blacklist.models import (
    BlacklistedToken,
    OutstandingToken,
)

from core.models import BaseModel
from users.managers import AddressManager, OTPManager, UserManager

RESERVED_USERNAMES = {'me'}


class User(BaseModel, AbstractUser):
    email = models.EmailField(unique=True)
    phone_number = PhoneNumberField(blank=True)
    email_verified_at = models.DateTimeField(null=True, blank=True)
    bio = models.TextField(blank=True)
    avatar = models.ImageField(upload_to='avatars/', null=True, blank=True)

    objects = UserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['username']

    def __str__(self):
        return self.username

    def clean(self):
        super().clean()
        self.email = self.email.lower()
        if self.username.lower() in RESERVED_USERNAMES:
            raise ValidationError({'username': 'This username is reserved.'})

    def validate_unique(self, exclude=None):
        exclude = set(exclude or ())
        super().validate_unique(exclude=exclude | {'email', 'username'})
        other_users = User.all_objects.exclude(pk=self.pk)
        errors = {}
        if (
            'email' not in exclude
            and other_users.filter(email__iexact=self.email).exists()
        ):
            errors['email'] = 'A user with this email already exists.'
        if (
            'username' not in exclude
            and other_users.filter(username__iexact=self.username).exists()
        ):
            errors['username'] = 'This username is already taken.'
        if errors:
            raise ValidationError(errors)

    def mark_email_verified(self):
        self.email_verified_at = timezone.now()
        self.save(update_fields=['email_verified_at', 'updated_at'])
        update_last_login(None, self)

    def delete_account(self):
        with transaction.atomic():
            self.soft_delete()
            BlacklistedToken.objects.bulk_create(
                [
                    BlacklistedToken(token=token)
                    for token in OutstandingToken.objects.filter(
                        user_id=self.pk
                    )
                ],
                ignore_conflicts=True,
            )

    def record_login(self):
        if self.is_deleted:
            self.restore()
        update_last_login(None, self)


class OTP(BaseModel):
    HASH_SALT = 'users.otp'

    class Purpose(models.TextChoices):
        SIGNUP = 'signup', 'Signup'
        LOGIN = 'login', 'Login'

    email = models.EmailField()
    purpose = models.CharField(max_length=10, choices=Purpose.choices)
    code_hash = models.CharField(max_length=64)
    expires_at = models.DateTimeField()
    attempts = models.SmallIntegerField(default=0)
    verified_at = models.DateTimeField(null=True, blank=True)

    objects = OTPManager()

    def __str__(self):
        return f'{self.email} ({self.purpose})'

    @staticmethod
    def generate_code():
        length = settings.OTP_LENGTH
        return f'{secrets.randbelow(10**length):0{length}d}'

    @classmethod
    def hash_code(cls, code):
        return salted_hmac(cls.HASH_SALT, code, algorithm='sha256').hexdigest()

    def is_usable(self, now):
        return (
            self.verified_at is None
            and self.expires_at > now
            and self.attempts < settings.OTP_MAX_ATTEMPTS
        )

    def matches(self, code):
        return constant_time_compare(self.code_hash, self.hash_code(code))


class Address(BaseModel):
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name='addresses'
    )
    full_name = models.CharField(max_length=100)
    phone_number = PhoneNumberField()
    line1 = models.CharField(max_length=255)
    line2 = models.CharField(max_length=255, blank=True)
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100, blank=True)
    postal_code = models.CharField(max_length=20, blank=True)
    country = CountryField()

    objects = AddressManager()

    def __str__(self):
        return f'{self.full_name}, {self.line1}, {self.city}'
