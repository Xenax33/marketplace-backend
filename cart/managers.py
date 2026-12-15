from django.db import models

from core.managers import SoftDeleteQuerySet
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
