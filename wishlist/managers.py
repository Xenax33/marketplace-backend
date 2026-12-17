from django.db import transaction

from core.managers import SoftDeleteManager, SoftDeleteQuerySet
from products.models import ProductImage


class WishlistItemQuerySet(SoftDeleteQuerySet):
    def with_product_details(self):
        return (
            self.filter(product__deleted_at__isnull=True)
            .select_related('product__seller', 'product__category')
            .prefetch_related(
                ProductImage.objects.ordered_prefetch('product__images')
            )
        )


class WishlistItemManager(
    SoftDeleteManager.from_queryset(WishlistItemQuerySet)
):
    def add(self, user, product):
        user_model = self.model._meta.get_field('user').related_model
        with transaction.atomic():
            user_model.all_objects.select_for_update().get(pk=user.pk)
            existing = self.filter(
                user_id=user.pk, product_id=product.pk
            ).first()
            if existing is not None:
                return existing
            return self.create(user=user, product=product)
