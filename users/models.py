from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models
from phonenumber_field.modelfields import PhoneNumberField

from core.models import BaseModel
from users.managers import UserManager


class User(BaseModel, AbstractUser):
    phone_number = PhoneNumberField(unique=True)
    bio = models.TextField(blank=True)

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
