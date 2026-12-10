import django_filters

from listings.models import Listing


class ListingFilter(django_filters.FilterSet):
    category = django_filters.CharFilter(field_name='category__slug')
    min_price = django_filters.NumberFilter(
        field_name='price', lookup_expr='gte'
    )
    max_price = django_filters.NumberFilter(
        field_name='price', lookup_expr='lte'
    )
    city = django_filters.CharFilter(lookup_expr='iexact')
    seller = django_filters.CharFilter(
        field_name='seller__username', lookup_expr='iexact'
    )

    class Meta:
        model = Listing
        fields = (
            'category',
            'min_price',
            'max_price',
            'city',
            'condition',
            'seller',
        )


class MyListingFilter(django_filters.FilterSet):
    class Meta:
        model = Listing
        fields = ('status',)
