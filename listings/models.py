from cloudinary.models import CloudinaryField
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from core.models import BaseModel, SoftDeleteManager, SoftDeleteQuerySet


class Category(BaseModel):
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=100)

    class Meta:
        verbose_name_plural = 'categories'

    def __str__(self):
        return self.name

    def validate_unique(self, exclude=None):
        exclude = set(exclude or ())
        super().validate_unique(exclude=exclude)
        if 'slug' in exclude:
            return
        slug_taken = (
            Category.all_objects.filter(slug=self.slug)
            .exclude(pk=self.pk)
            .exists()
        )
        if slug_taken:
            raise ValidationError(
                {'slug': 'A category with this slug already exists.'}
            )


class ListingQuerySet(SoftDeleteQuerySet):
    def public(self):
        return self.filter(
            seller__deleted_at__isnull=True, seller__is_active=True
        )

    def browsable(self):
        return self.public().filter(status=Listing.Status.ACTIVE)

    def viewable(self):
        return self.public().filter(
            status__in=[Listing.Status.ACTIVE, Listing.Status.SOLD_OUT]
        )

    def with_images(self):
        return self.prefetch_related(
            models.Prefetch(
                'images',
                queryset=ListingImage.objects.order_by('position'),
                to_attr='ordered_images',
            )
        )

    def with_card_relations(self):
        return self.select_related('seller', 'category').with_images()


class Listing(BaseModel):
    class Condition(models.TextChoices):
        NEW = 'new', 'New'
        USED = 'used', 'Used'

    class Status(models.TextChoices):
        ACTIVE = 'active', 'Active'
        HIDDEN = 'hidden', 'Hidden'
        SOLD_OUT = 'sold_out', 'Sold out'

    seller = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='listings',
    )
    category = models.ForeignKey(
        Category, on_delete=models.PROTECT, related_name='listings'
    )
    title = models.CharField(max_length=120)
    description = models.TextField()
    price = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.PositiveIntegerField(default=1)
    condition = models.CharField(max_length=10, choices=Condition.choices)
    city = models.CharField(max_length=100)
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.ACTIVE
    )

    objects = SoftDeleteManager.from_queryset(ListingQuerySet)()
    all_objects = models.Manager.from_queryset(ListingQuerySet)()

    soft_delete_cascade = ('images',)

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        self.sync_status_with_quantity()
        update_fields = kwargs.get('update_fields')
        if update_fields is not None and 'quantity' in update_fields:
            kwargs['update_fields'] = {*update_fields, 'status'}
        super().save(*args, **kwargs)

    def sync_status_with_quantity(self):
        if self.quantity == 0 and self.status == self.Status.ACTIVE:
            self.status = self.Status.SOLD_OUT
        elif self.quantity > 0 and self.status == self.Status.SOLD_OUT:
            self.status = self.Status.ACTIVE


class ListingImage(BaseModel):
    listing = models.ForeignKey(
        Listing, on_delete=models.CASCADE, related_name='images'
    )
    image = CloudinaryField('image', folder='listings')
    position = models.SmallIntegerField(default=0)

    def __str__(self):
        return f'Image {self.position} of listing {self.listing_id}'
