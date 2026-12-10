from django.conf import settings
from django.db import models

from core.models import BaseModel, SoftDeleteManager, SoftDeleteQuerySet
from products.models import Product, ProductImage


class CartItemQuerySet(SoftDeleteQuerySet):
    def with_product_details(self):
        return (
            self.filter(product__deleted_at__isnull=True)
            .select_related('product__seller', 'product__category')
            .prefetch_related(
                models.Prefetch(
                    'product__images',
                    queryset=ProductImage.objects.order_by('position'),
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
    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name='cart_items'
    )
    quantity = models.IntegerField(default=1)

    objects = SoftDeleteManager.from_queryset(CartItemQuerySet)()
    all_objects = models.Manager.from_queryset(CartItemQuerySet)()

    def __str__(self):
        return f'{self.quantity} x product {self.product_id}'

    @property
    def unavailable_reason(self):
        product = self.product
        is_publicly_visible = (
            product.status != Product.Status.HIDDEN
            and product.seller.is_active
            and not product.seller.is_deleted
            and not product.category.is_deleted
        )
        if not is_publicly_visible:
            return self.UnavailableReason.UNAVAILABLE
        if product.status == Product.Status.SOLD_OUT:
            return self.UnavailableReason.SOLD_OUT
        if self.quantity > product.quantity:
            return self.UnavailableReason.NOT_ENOUGH_STOCK
        return None

    @property
    def is_available(self):
        return self.unavailable_reason is None

    @property
    def subtotal(self):
        return self.product.price * self.quantity
