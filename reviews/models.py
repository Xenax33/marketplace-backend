from django.db import models

from core.models import BaseModel
from reviews.managers import ReviewManager


class Review(BaseModel):
    order = models.ForeignKey(
        'orders.Order', on_delete=models.PROTECT, related_name='reviews'
    )
    rating = models.SmallIntegerField()
    comment = models.TextField()

    objects = ReviewManager()

    def __str__(self):
        return f'{self.rating}-star review of order {self.order_id}'
