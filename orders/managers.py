from django.db import models

from core.managers import SoftDeleteQuerySet


class OrderQuerySet(SoftDeleteQuerySet):
    def for_list(self):
        return self.select_related('buyer', 'seller').prefetch_related('items')

    def for_detail(self):
        status_history = self.model._meta.get_field(
            'status_history'
        ).related_model
        return self.for_list().prefetch_related(
            'payments',
            models.Prefetch(
                'status_history',
                queryset=status_history.objects.select_related(
                    'changed_by'
                ).order_by('created_at'),
            ),
        )
