from django.contrib import admin

from core.admin import SoftDeleteAdminMixin
from listings.forms import CategoryAdminForm
from listings.models import Category, Listing, ListingImage


@admin.register(Category)
class CategoryAdmin(SoftDeleteAdminMixin, admin.ModelAdmin):
    form = CategoryAdminForm
    list_display = ('name', 'slug', 'created_at', 'is_deleted')
    search_fields = ('name', 'slug')
    prepopulated_fields = {'slug': ('name',)}
    ordering = ('name',)


class ListingImageInline(admin.TabularInline):
    model = ListingImage
    fields = ('image', 'position')
    ordering = ('position',)
    extra = 0


@admin.register(Listing)
class ListingAdmin(SoftDeleteAdminMixin, admin.ModelAdmin):
    list_display = (
        'title',
        'seller',
        'category',
        'price',
        'quantity',
        'status',
        'condition',
        'created_at',
        'is_deleted',
    )
    list_filter = ('status', 'condition', 'category')
    list_select_related = ('seller', 'category')
    search_fields = ('title', 'seller__username', 'seller__phone_number')
    raw_id_fields = ('seller',)
    ordering = ('-created_at',)
    readonly_fields = ('created_at', 'updated_at', 'deleted_at')
    inlines = (ListingImageInline,)


@admin.register(ListingImage)
class ListingImageAdmin(SoftDeleteAdminMixin, admin.ModelAdmin):
    list_display = (
        '__str__',
        'listing',
        'position',
        'created_at',
        'is_deleted',
    )
    list_select_related = ('listing',)
    search_fields = ('listing__title',)
    raw_id_fields = ('listing',)
    ordering = ('-created_at',)
    readonly_fields = ('created_at', 'updated_at', 'deleted_at')
