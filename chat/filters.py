import django_filters

from chat.models import Message


class MessageFilter(django_filters.FilterSet):
    after = django_filters.NumberFilter(field_name='pk', lookup_expr='gt')

    class Meta:
        model = Message
        fields = ('after',)
