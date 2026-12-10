from django.utils import timezone

from users.models import Address


def unset_default_addresses(user_id, exclude_pk=None):
    Address.objects.filter(user_id=user_id, is_default=True).exclude(
        pk=exclude_pk
    ).update(is_default=False, updated_at=timezone.now())
