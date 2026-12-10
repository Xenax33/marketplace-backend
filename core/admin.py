from django.contrib import admin, messages


class DeletedListFilter(admin.SimpleListFilter):
    title = 'deleted'
    parameter_name = 'deleted'

    def lookups(self, request, model_admin):
        return (('no', 'No'), ('yes', 'Yes'))

    def queryset(self, request, queryset):
        if self.value() == 'no':
            return queryset.alive()
        if self.value() == 'yes':
            return queryset.deleted()
        return queryset


class SoftDeleteAdminMixin:
    actions = ('restore_selected',)

    def get_queryset(self, request):
        queryset = self.model.all_objects.get_queryset()
        ordering = self.get_ordering(request)
        if ordering:
            queryset = queryset.order_by(*ordering)
        return queryset

    def get_list_filter(self, request):
        return (*super().get_list_filter(request), DeletedListFilter)

    def get_deleted_objects(self, objs, request):
        # Django's collector simulates a real cascade and is blocked by
        # PROTECT relations, neither of which applies to a soft delete.
        to_delete = [str(obj) for obj in objs]
        model_count = {self.model._meta.verbose_name_plural: len(to_delete)}
        perms_needed = (
            set()
            if self.has_delete_permission(request)
            else {self.model._meta.verbose_name}
        )
        return to_delete, model_count, perms_needed, []

    @admin.display(boolean=True, description='deleted')
    def is_deleted(self, obj):
        return obj.is_deleted

    @admin.action(description='Restore selected %(verbose_name_plural)s')
    def restore_selected(self, request, queryset):
        restored = queryset.deleted().restore()
        self.message_user(
            request, f'Restored {restored} item(s).', messages.SUCCESS
        )
