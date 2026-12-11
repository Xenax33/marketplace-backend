from django.contrib import admin

from core.admin import SoftDeleteAdminMixin
from reviews.models import Review


@admin.register(Review)
class ReviewAdmin(SoftDeleteAdminMixin, admin.ModelAdmin):
    list_display = ('__str__', 'order', 'rating', 'created_at', 'is_deleted')
    list_filter = ('rating',)
    list_select_related = ('order',)
    search_fields = ('comment', '=order__id')
    raw_id_fields = ('order',)
    ordering = ('-created_at',)
    readonly_fields = ('created_at', 'updated_at', 'deleted_at')
