from django.contrib import admin

from core.admin import SoftDeleteAdminMixin
from products.forms import CategoryAdminForm
from products.models import Category, Product, ProductImage


@admin.register(Category)
class CategoryAdmin(SoftDeleteAdminMixin, admin.ModelAdmin):
    form = CategoryAdminForm
    list_display = ('name', 'slug', 'created_at', 'is_deleted')
    search_fields = ('name', 'slug')
    prepopulated_fields = {'slug': ('name',)}
    ordering = ('name',)


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    fields = ('image', 'position')
    ordering = ('position',)
    extra = 0


@admin.register(Product)
class ProductAdmin(SoftDeleteAdminMixin, admin.ModelAdmin):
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
    inlines = (ProductImageInline,)
