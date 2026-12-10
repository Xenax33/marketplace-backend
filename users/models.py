from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models
from phonenumber_field.modelfields import PhoneNumberField

from core.models import BaseModel
from users.managers import UserManager


class User(BaseModel, AbstractUser):
    email = models.EmailField(unique=True)
    phone_number = PhoneNumberField(blank=True)
    phone_verified_at = models.DateTimeField(null=True, blank=True)
    bio = models.TextField(blank=True)

    objects = UserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['username']

    def __str__(self):
        return self.username

    def clean(self):
        super().clean()
        self.email = self.email.lower()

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
