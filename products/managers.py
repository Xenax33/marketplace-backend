from django.db import models

from core.managers import SoftDeleteQuerySet


class ProductQuerySet(SoftDeleteQuerySet):
    def public(self):
        return self.filter(
            seller__deleted_at__isnull=True,
            seller__is_active=True,
            category__deleted_at__isnull=True,
        )

    def browsable(self):
        return self.public().filter(status=self.model.Status.ACTIVE)

    def viewable(self):
        return self.public().filter(
            status__in=[self.model.Status.ACTIVE, self.model.Status.SOLD_OUT]
        )

    def with_images(self):
        product_image = self.model._meta.get_field('images').related_model
        return self.prefetch_related(
            product_image.objects.ordered_prefetch('images')
        )

    def lock_for_update(self, product_ids):
        products = (
            self.select_related('seller', 'category')
            .select_for_update(of=('self',))
            .filter(pk__in=product_ids)
            .order_by('pk')
        )
        return {product.pk: product for product in products}

    def with_card_relations(self):
        return self.select_related('seller', 'category').with_images()


class ProductImageQuerySet(SoftDeleteQuerySet):
    def ordered_prefetch(self, lookup):
        return models.Prefetch(
            lookup,
            queryset=self.order_by('position'),
            to_attr='ordered_images',
        )
