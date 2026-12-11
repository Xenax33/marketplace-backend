from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.utils import timezone

from core.admin import SoftDeleteAdminMixin
from users.forms import UserChangeAdminForm, UserCreationAdminForm
from users.models import PhoneOTP, User


@admin.register(User)
class UserAdmin(SoftDeleteAdminMixin, DjangoUserAdmin):
    form = UserChangeAdminForm
    add_form = UserCreationAdminForm
    list_display = (
        'username',
        'phone_number',
        'phone_verified_at',
        'is_active',
        'is_staff',
        'created_at',
        'is_deleted',
    )
    list_filter = ('is_active', 'is_staff', 'is_superuser')
    search_fields = (
        'username',
        'phone_number',
        'first_name',
        'last_name',
        'email',
    )
    ordering = ('-created_at',)
    readonly_fields = (
        'phone_verified_at',
        'last_login',
        'date_joined',
        'created_at',
        'updated_at',
        'deleted_at',
    )
    fieldsets = (
        (
            None,
            {
                'fields': (
                    'phone_number',
                    'phone_verified_at',
                    'username',
                    'password',
                ),
            },
        ),
        (
            'Personal info',
            {'fields': ('first_name', 'last_name', 'email', 'bio')},
        ),
        (
            'Permissions',
            {
                'fields': (
                    'is_active',
                    'is_staff',
                    'is_superuser',
                    'groups',
                    'user_permissions',
                ),
            },
        ),
        (
            'Important dates',
            {
                'fields': (
                    'last_login',
                    'date_joined',
                    'created_at',
                    'updated_at',
                    'deleted_at',
                ),
            },
        ),
    )
    add_fieldsets = (
        (
            None,
            {
                'classes': ('wide',),
                'fields': (
                    'phone_number',
                    'username',
                    'usable_password',
                    'password1',
                    'password2',
                ),
            },
        ),
    )

    def save_model(self, request, obj, form, change):
        if not change:
            obj.phone_verified_at = timezone.now()
        super().save_model(request, obj, form, change)


@admin.register(PhoneOTP)
class PhoneOTPAdmin(SoftDeleteAdminMixin, admin.ModelAdmin):
    list_display = (
        'phone_number',
        'purpose',
        'created_at',
        'expires_at',
        'attempts',
        'verified_at',
        'is_deleted',
    )
    list_filter = ('purpose',)
    search_fields = ('phone_number',)
    ordering = ('-created_at',)
    readonly_fields = (
        'phone_number',
        'purpose',
        'code_hash',
        'expires_at',
        'attempts',
        'verified_at',
        'created_at',
        'updated_at',
        'deleted_at',
    )

    def has_add_permission(self, request):
        return False
