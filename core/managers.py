from django.db import models, transaction
from django.utils import timezone


class SoftDeleteQuerySet(models.QuerySet):
    def delete(self):
        with transaction.atomic():
            for relation in self.model.soft_delete_cascade:
                reverse_relation = self.model._meta.get_field(relation)
                reverse_relation.related_model.objects.filter(
                    **{f'{reverse_relation.field.name}__in': self}
                ).delete()
            return self.update(deleted_at=timezone.now())

    def hard_delete(self):
        return super().delete()

    def restore(self):
        return self.update(deleted_at=None)

    def alive(self):
        return self.filter(deleted_at__isnull=True)

    def deleted(self):
        return self.filter(deleted_at__isnull=False)


class SoftDeleteManager(models.Manager.from_queryset(SoftDeleteQuerySet)):
    def get_queryset(self):
        return super().get_queryset().alive()
