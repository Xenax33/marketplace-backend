from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import BooleanField, Exists, Max, OuterRef, Value

from core.managers import SoftDeleteManager, SoftDeleteQuerySet

MAX_PRODUCT_IMAGES = 5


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

    def with_wishlisted(self, user):
        if not user.is_authenticated:
            return self.annotate(
                is_wishlisted=Value(False, output_field=BooleanField())
            )
        wishlist_item = self.model._meta.get_field(
            'wishlist_items'
        ).related_model
        return self.annotate(
            is_wishlisted=Exists(
                wishlist_item.objects.filter(
                    user_id=user.pk, product_id=OuterRef('pk')
                )
            )
        )

    def with_card_relations(self):
        return self.select_related('seller', 'category').with_images()


class ProductImageQuerySet(SoftDeleteQuerySet):
    def ordered_prefetch(self, lookup):
        return models.Prefetch(
            lookup,
            queryset=self.order_by('position'),
            to_attr='ordered_images',
        )


class ProductImageManager(
    SoftDeleteManager.from_queryset(ProductImageQuerySet)
):
    def add(self, product, image, position=None):
        product_model = self.model._meta.get_field('product').related_model
        with transaction.atomic():
            product = product_model.objects.select_for_update().get(
                pk=product.pk
            )
            if product.images.count() >= MAX_PRODUCT_IMAGES:
                raise ValidationError(
                    {
                        'image': (
                            'A product can have at most '
                            f'{MAX_PRODUCT_IMAGES} images.'
                        )
                    }
                )
            if position is None:
                last_position = product.images.aggregate(Max('position'))[
                    'position__max'
                ]
                position = 0 if last_position is None else last_position + 1
            return self.create(product=product, image=image, position=position)
