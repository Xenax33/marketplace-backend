from django.core.exceptions import ValidationError
from django.db import models, transaction

from core.managers import SoftDeleteManager, SoftDeleteQuerySet
from products.models import ProductImage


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


class CartItemManager(SoftDeleteManager.from_queryset(CartItemQuerySet)):
    def add(self, user, product, quantity):
        user_model = self.model._meta.get_field('user').related_model
        with transaction.atomic():
            user_model.all_objects.select_for_update().get(pk=user.pk)
            existing = self.filter(
                user_id=user.pk, product_id=product.pk
            ).first()
            in_cart = existing.quantity if existing else 0
            if in_cart + quantity > product.quantity:
                raise ValidationError(
                    {
                        'quantity': (
                            f'Only {product.quantity} available '
                            f'({in_cart} already in your cart).'
                        )
                    }
                )
            if existing is None:
                return self.create(
                    user=user, product=product, quantity=quantity
                )
            existing.quantity += quantity
            existing.save(update_fields=['quantity', 'updated_at'])
            return existing
