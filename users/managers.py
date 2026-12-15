import math

from django.conf import settings
from django.contrib.auth.base_user import BaseUserManager
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.module_loading import import_string

from core.exceptions import CooldownError
from core.managers import SoftDeleteManager, SoftDeleteQuerySet

INVALID_OTP_MESSAGE = 'Invalid or expired code.'
ADDRESS_EXISTS_MESSAGE = 'You already have an address.'


class UserManager(SoftDeleteManager, BaseUserManager):
    use_in_migrations = True

    def create_user(
        self, phone_number, username, password=None, **extra_fields
    ):
        extra_fields.setdefault('is_staff', False)
        extra_fields.setdefault('is_superuser', False)
        return self._create_user(
            phone_number, username, password, **extra_fields
        )

    def create_superuser(
        self, phone_number, username, password=None, **extra_fields
    ):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('phone_verified_at', timezone.now())
        if extra_fields['is_staff'] is not True:
            raise ValueError('Superuser must have is_staff=True.')
        if extra_fields['is_superuser'] is not True:
            raise ValueError('Superuser must have is_superuser=True.')
        return self._create_user(
            phone_number, username, password, **extra_fields
        )

    def register(self, phone_number, username, password):
        user = self.model.all_objects.filter(phone_number=phone_number).first()
        if user is None:
            return self.create_user(
                phone_number=phone_number, username=username, password=password
            )
        user.username = username
        user.set_password(password)
        user.deleted_at = None
        user.save(
            update_fields=['username', 'password', 'deleted_at', 'updated_at']
        )
        return user

    def _create_user(self, phone_number, username, password, **extra_fields):
        user = self.model(
            phone_number=phone_number,
            username=self.model.normalize_username(username),
            **extra_fields,
        )
        user.set_password(password)
        user.save(using=self._db)
        return user


class OTPQuerySet(SoftDeleteQuerySet):
    def latest_for(self, phone_number, purpose):
        return (
            self.filter(phone_number=phone_number, purpose=purpose)
            .order_by('-created_at')
            .first()
        )


class OTPManager(SoftDeleteManager.from_queryset(OTPQuerySet)):
    def issue(self, phone_number, purpose):
        with transaction.atomic():
            self.lock_sending(phone_number, purpose)
            now = timezone.now()
            latest = self.latest_for(phone_number, purpose)
            if latest is not None:
                available_at = latest.created_at + settings.OTP_RESEND_COOLDOWN
                if available_at > now:
                    raise CooldownError(
                        wait=math.ceil((available_at - now).total_seconds())
                    )

            code = self.model.generate_code()
            self.create(
                phone_number=phone_number,
                purpose=purpose,
                code_hash=self.model.hash_code(code),
                expires_at=now + settings.OTP_EXPIRY,
            )
        import_string(settings.OTP_SENDER)().send(phone_number, code)

    def verify(self, phone_number, purpose, code):
        now = timezone.now()
        is_correct = False
        with transaction.atomic():
            otp = self.select_for_update().latest_for(phone_number, purpose)
            if otp is not None and otp.is_usable(now):
                is_correct = otp.matches(code)
                if is_correct:
                    otp.verified_at = now
                    otp.save(update_fields=['verified_at', 'updated_at'])
                else:
                    otp.attempts += 1
                    otp.save(update_fields=['attempts', 'updated_at'])
        if not is_correct:
            raise ValidationError({'otp': INVALID_OTP_MESSAGE})

    def lock_sending(self, phone_number, purpose):
        with transaction.get_connection().cursor() as cursor:
            cursor.execute(
                'SELECT pg_advisory_xact_lock(hashtext(%s))',
                [f'otp:{phone_number}:{purpose}'],
            )


class AddressManager(SoftDeleteManager):
    def create_for_user(self, user, **fields):
        user_model = self.model._meta.get_field('user').related_model
        with transaction.atomic():
            user_model.all_objects.select_for_update().get(pk=user.pk)
            if self.filter(user_id=user.pk).exists():
                raise ValidationError(ADDRESS_EXISTS_MESSAGE)
            return self.create(user=user, **fields)
