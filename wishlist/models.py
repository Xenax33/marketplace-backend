from django.conf import settings
from django.db import models

from core.models import BaseModel
from products.models import Product
from wishlist.managers import WishlistItemManager, WishlistItemQuerySet


class WishlistItem(BaseModel):
    class UnavailableReason(models.TextChoices):
        UNAVAILABLE = 'unavailable', 'Unavailable'
        SOLD_OUT = 'sold_out', 'Sold out'

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='wishlist_items',
    )
    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name='wishlist_items'
    )

    objects = WishlistItemManager()
    all_objects = models.Manager.from_queryset(WishlistItemQuerySet)()

    def __str__(self):
        return f'Product {self.product_id} in wishlist of {self.user_id}'

    @property
    def unavailable_reason(self):
        if not self.product.is_publicly_visible:
            return self.UnavailableReason.UNAVAILABLE
        if self.product.status == Product.Status.SOLD_OUT:
            return self.UnavailableReason.SOLD_OUT
        return None

    @property
    def is_available(self):
        return self.unavailable_reason is None
