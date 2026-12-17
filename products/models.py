from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction

from core.managers import SoftDeleteManager
from core.models import BaseModel
from notifications.models import Notification
from products.managers import ProductImageManager, ProductQuerySet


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

    soft_delete_cascade = ('images', 'cart_items', 'wishlist_items')

    def __str__(self):
        return self.title

    @classmethod
    def from_db(cls, db, field_names, values):
        product = super().from_db(db, field_names, values)
        product._loaded_values = dict(zip(field_names, values, strict=True))
        return product

    def save(self, *args, **kwargs):
        self.sync_status_with_quantity()
        update_fields = kwargs.get('update_fields')
        if update_fields is not None and 'quantity' in update_fields:
            kwargs['update_fields'] = {*update_fields, 'status'}
        with transaction.atomic(savepoint=False):
            super().save(*args, **kwargs)
            self.notify_wishlist_changes()
        self._loaded_values = {'status': self.status, 'price': self.price}

    def notify_wishlist_changes(self):
        loaded = getattr(self, '_loaded_values', None)
        if loaded is None or self.is_deleted:
            return
        if self.status != self.Status.ACTIVE:
            return
        back_in_stock = loaded.get('status') == self.Status.SOLD_OUT
        price_dropped = self.price < loaded.get('price', self.price)
        if not (back_in_stock or price_dropped):
            return
        if not self.is_publicly_visible:
            return
        if back_in_stock:
            Notification.objects.notify_wishlist_back_in_stock(self)
        else:
            Notification.objects.notify_wishlist_price_drop(
                self, loaded['price']
            )

    @property
    def is_publicly_visible(self):
        return (
            self.status != self.Status.HIDDEN
            and self.seller.is_active
            and not self.seller.is_deleted
            and not self.category.is_deleted
        )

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

    objects = ProductImageManager()

    def __str__(self):
        return f'Image {self.position} of product {self.product_id}'
