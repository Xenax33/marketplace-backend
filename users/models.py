from cloudinary.models import CloudinaryField
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models
from django_countries.fields import CountryField
from phonenumber_field.modelfields import PhoneNumberField

from core.models import BaseModel
from users.managers import UserManager


class User(BaseModel, AbstractUser):
    phone_number = PhoneNumberField(unique=True)
    phone_verified_at = models.DateTimeField(null=True, blank=True)
    bio = models.TextField(blank=True)
    avatar = CloudinaryField('avatar', folder='avatars', null=True, blank=True)

    objects = UserManager()

    USERNAME_FIELD = 'phone_number'
    REQUIRED_FIELDS = ['username']

    def __str__(self):
        return self.username

    def validate_unique(self, exclude=None):
        exclude = set(exclude or ())
        super().validate_unique(exclude=exclude | {'phone_number', 'username'})
        other_users = User.all_objects.exclude(pk=self.pk)
        errors = {}
        if (
            'phone_number' not in exclude
            and other_users.filter(phone_number=self.phone_number).exists()
        ):
            errors['phone_number'] = (
                'A user with this phone number already exists.'
            )
        if (
            'username' not in exclude
            and other_users.filter(username__iexact=self.username).exists()
        ):
            errors['username'] = 'A user with this username already exists.'
        if errors:
            raise ValidationError(errors)


class PhoneOTP(BaseModel):
    class Purpose(models.TextChoices):
        SIGNUP = 'signup', 'Signup'
        LOGIN = 'login', 'Login'

    phone_number = PhoneNumberField()
    purpose = models.CharField(max_length=10, choices=Purpose.choices)
    code_hash = models.CharField(max_length=64)
    expires_at = models.DateTimeField()
    attempts = models.SmallIntegerField(default=0)
    verified_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f'{self.phone_number} ({self.purpose})'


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
    is_default = models.BooleanField(default=False)

    def __str__(self):
        return f'{self.full_name}, {self.line1}, {self.city}'
