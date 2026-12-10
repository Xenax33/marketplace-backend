from django.conf import settings
from django.db import models

from core.models import BaseModel, SoftDeleteManager, SoftDeleteQuerySet
from listings.models import Listing, ListingImage


class CartItemQuerySet(SoftDeleteQuerySet):
    def with_listing_details(self):
        return (
            self.filter(listing__deleted_at__isnull=True)
            .select_related('listing__seller', 'listing__category')
            .prefetch_related(
                models.Prefetch(
                    'listing__images',
                    queryset=ListingImage.objects.order_by('position'),
                    to_attr='ordered_images',
                )
            )
        )


class CartItem(BaseModel):
    class UnavailableReason(models.TextChoices):
        UNAVAILABLE = 'unavailable', 'Unavailable'
        SOLD_OUT = 'sold_out', 'Sold out'
        NOT_ENOUGH_STOCK = 'not_enough_stock', 'Not enough stock'

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='cart_items',
    )
    listing = models.ForeignKey(
        Listing, on_delete=models.CASCADE, related_name='cart_items'
    )
    quantity = models.IntegerField(default=1)

    objects = SoftDeleteManager.from_queryset(CartItemQuerySet)()
    all_objects = models.Manager.from_queryset(CartItemQuerySet)()

    def __str__(self):
        return f'{self.quantity} x listing {self.listing_id}'

    @property
    def unavailable_reason(self):
        listing = self.listing
        is_publicly_visible = (
            listing.status != Listing.Status.HIDDEN
            and listing.seller.is_active
            and not listing.seller.is_deleted
            and not listing.category.is_deleted
        )
        if not is_publicly_visible:
            return self.UnavailableReason.UNAVAILABLE
        if listing.status == Listing.Status.SOLD_OUT:
            return self.UnavailableReason.SOLD_OUT
        if self.quantity > listing.quantity:
            return self.UnavailableReason.NOT_ENOUGH_STOCK
        return None

    @property
    def is_available(self):
        return self.unavailable_reason is None

    @property
    def subtotal(self):
        return self.listing.price * self.quantity
