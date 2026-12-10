from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from core.admin import SoftDeleteAdminMixin
from users.forms import UserChangeAdminForm, UserCreationAdminForm
from users.models import User


@admin.register(User)
class UserAdmin(SoftDeleteAdminMixin, DjangoUserAdmin):
    form = UserChangeAdminForm
    add_form = UserCreationAdminForm
    list_display = (
        'username',
        'phone_number',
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
        'last_login',
        'date_joined',
        'created_at',
        'updated_at',
        'deleted_at',
    )
    fieldsets = (
        (None, {'fields': ('phone_number', 'username', 'password')}),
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
