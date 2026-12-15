from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from core.managers import SoftDeleteManager
from core.models import BaseModel
from products.managers import ProductImageQuerySet, ProductQuerySet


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


class Product(BaseModel):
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
        related_name='products',
    )
    category = models.ForeignKey(
        Category, on_delete=models.PROTECT, related_name='products'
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

    objects = SoftDeleteManager.from_queryset(ProductQuerySet)()
    all_objects = models.Manager.from_queryset(ProductQuerySet)()

    soft_delete_cascade = ('images', 'cart_items')

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        self.sync_status_with_quantity()
        update_fields = kwargs.get('update_fields')
        if update_fields is not None and 'quantity' in update_fields:
            kwargs['update_fields'] = {*update_fields, 'status'}
        super().save(*args, **kwargs)

    def add_stock(self, quantity):
        self.quantity += quantity
        self.save(update_fields=['quantity', 'updated_at'])

    def remove_stock(self, quantity):
        self.quantity -= quantity
        self.save(update_fields=['quantity', 'updated_at'])

    def sync_status_with_quantity(self):
        if self.quantity == 0 and self.status == self.Status.ACTIVE:
            self.status = self.Status.SOLD_OUT
        elif self.quantity > 0 and self.status == self.Status.SOLD_OUT:
            self.status = self.Status.ACTIVE


class ProductImage(BaseModel):
    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name='images'
    )
    image = models.ImageField(upload_to='products/')
    position = models.SmallIntegerField(default=0)

    objects = SoftDeleteManager.from_queryset(ProductImageQuerySet)()

    def __str__(self):
        return f'Image {self.position} of product {self.product_id}'
