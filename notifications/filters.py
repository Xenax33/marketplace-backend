import django_filters

from notifications.models import Notification

READ_STATES = (('true', 'true'), ('false', 'false'))


class NotificationFilter(django_filters.FilterSet):
    is_read = django_filters.ChoiceFilter(
        choices=READ_STATES, method='filter_is_read'
    )

    class Meta:
        model = Notification
        fields = ('is_read',)

    def filter_is_read(self, queryset, name, value):
        return queryset.filter(read_at__isnull=value == 'false')
