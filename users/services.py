import math
import secrets

from django.conf import settings
from django.contrib.auth.models import update_last_login
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from django.utils.module_loading import import_string
from rest_framework.exceptions import Throttled, ValidationError
from rest_framework_simplejwt.tokens import RefreshToken

from users.models import Address, PhoneOTP, User

OTP_HASH_SALT = 'users.services.otp'
INVALID_OTP_MESSAGE = 'Invalid or expired code.'


def hash_otp(code):
    return salted_hmac(OTP_HASH_SALT, code, algorithm='sha256').hexdigest()


def generate_otp():
    length = settings.OTP_LENGTH
    return f'{secrets.randbelow(10**length):0{length}d}'


def lock_otp_sending(phone_number, purpose):
    with transaction.get_connection().cursor() as cursor:
        cursor.execute(
            'SELECT pg_advisory_xact_lock(hashtext(%s))',
            [f'otp:{phone_number}:{purpose}'],
        )


def send_otp(phone_number, purpose):
    with transaction.atomic():
        lock_otp_sending(phone_number, purpose)
        now = timezone.now()
        latest_otp = (
            PhoneOTP.objects.filter(phone_number=phone_number, purpose=purpose)
            .order_by('-created_at')
            .first()
        )
        if latest_otp:
            available_at = latest_otp.created_at + settings.OTP_RESEND_COOLDOWN
            if available_at > now:
                raise Throttled(
                    wait=math.ceil((available_at - now).total_seconds())
                )

        code = generate_otp()
        PhoneOTP.objects.create(
            phone_number=phone_number,
            purpose=purpose,
            code_hash=hash_otp(code),
            expires_at=now + settings.OTP_EXPIRY,
        )
    import_string(settings.OTP_SENDER)().send(phone_number, code)


def verify_otp(phone_number, purpose, code):
    invalid = ValidationError({'otp': [INVALID_OTP_MESSAGE]})
    now = timezone.now()
    otp = (
        PhoneOTP.objects.filter(phone_number=phone_number, purpose=purpose)
        .order_by('-created_at')
        .first()
    )
    if (
        otp is None
        or otp.verified_at is not None
        or otp.expires_at <= now
        or otp.attempts >= settings.OTP_MAX_ATTEMPTS
    ):
        raise invalid

    if not constant_time_compare(otp.code_hash, hash_otp(code)):
        otp.attempts = F('attempts') + 1
        otp.save(update_fields=['attempts', 'updated_at'])
        raise invalid

    # Conditional update so two concurrent requests can't both use the code.
    marked_used = PhoneOTP.objects.filter(
        pk=otp.pk, verified_at__isnull=True
    ).update(verified_at=now, updated_at=now)
    if not marked_used:
        raise invalid


def issue_tokens(user):
    refresh = RefreshToken.for_user(user)
    return {'refresh': str(refresh), 'access': str(refresh.access_token)}


def register_user(phone_number, username, password):
    with transaction.atomic():
        user = User.all_objects.filter(phone_number=phone_number).first()
        if user is None:
            user = User.objects.create_user(
                phone_number=phone_number,
                username=username,
                password=password,
            )
        else:
            user.username = username
            user.set_password(password)
            user.deleted_at = None
            user.save(
                update_fields=[
                    'username',
                    'password',
                    'deleted_at',
                    'updated_at',
                ]
            )
        send_otp(phone_number, PhoneOTP.Purpose.SIGNUP)
    return user


def verify_signup(phone_number, otp):
    verify_otp(phone_number, PhoneOTP.Purpose.SIGNUP, otp)
    user = User.all_objects.filter(
        phone_number=phone_number,
        phone_verified_at__isnull=True,
        is_active=True,
    ).first()
    if user is None:
        raise ValidationError({'otp': [INVALID_OTP_MESSAGE]})

    user.phone_verified_at = timezone.now()
    user.save(update_fields=['phone_verified_at', 'updated_at'])
    update_last_login(None, user)
    return issue_tokens(user)


def request_login_otp(phone_number):
    send_otp(phone_number, PhoneOTP.Purpose.LOGIN)


def verify_login(phone_number, otp):
    verify_otp(phone_number, PhoneOTP.Purpose.LOGIN, otp)
    user = User.all_objects.filter(
        phone_number=phone_number,
        phone_verified_at__isnull=False,
        is_active=True,
    ).first()
    if user is None:
        raise ValidationError({'otp': [INVALID_OTP_MESSAGE]})

    if user.is_deleted:
        user.restore()
    update_last_login(None, user)
    return issue_tokens(user)


def unset_default_addresses(user_id, exclude_pk=None):
    Address.objects.filter(user_id=user_id, is_default=True).exclude(
        pk=exclude_pk
    ).update(is_default=False, updated_at=timezone.now())


def lock_address_changes(user_id):
    User.all_objects.select_for_update().get(pk=user_id)
