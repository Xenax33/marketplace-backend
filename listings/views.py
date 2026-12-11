from django.shortcuts import get_object_or_404
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import SearchFilter
from rest_framework.generics import (
    CreateAPIView,
    ListAPIView,
    ListCreateAPIView,
    RetrieveAPIView,
    RetrieveUpdateDestroyAPIView,
)
from rest_framework.permissions import AllowAny

from core.filters import StableOrderingFilter
from listings.filters import ListingFilter, MyListingFilter
from listings.models import Category, Listing, ListingImage
from listings.serializers import (
    CategorySerializer,
    ListingDetailSerializer,
    ListingImagePositionSerializer,
    ListingImageSerializer,
    ListingListSerializer,
    MyListingSerializer,
)


class CategoryListAPIView(ListAPIView):
    queryset = Category.objects.order_by('name')
    serializer_class = CategorySerializer
    permission_classes = (AllowAny,)
    pagination_class = None


class ListingListAPIView(ListAPIView):
    queryset = Listing.objects.browsable().with_card_relations()
    serializer_class = ListingListSerializer
    permission_classes = (AllowAny,)
    filter_backends = (DjangoFilterBackend, SearchFilter, StableOrderingFilter)
    filterset_class = ListingFilter
    search_fields = ('title', 'description')
    ordering_fields = ('price', 'created_at')
    ordering = ('-created_at',)


class ListingRetrieveAPIView(RetrieveAPIView):
    queryset = Listing.objects.viewable().with_card_relations()
    serializer_class = ListingDetailSerializer
    permission_classes = (AllowAny,)


class MyListingQuerysetMixin:
    def get_queryset(self):
        return (
            Listing.objects.filter(seller_id=self.request.user.pk)
            .select_related('category')
            .with_images()
            .order_by('-created_at')
        )


class MyListingListCreateAPIView(MyListingQuerysetMixin, ListCreateAPIView):
    serializer_class = MyListingSerializer
    filter_backends = (DjangoFilterBackend, SearchFilter)
    filterset_class = MyListingFilter
    search_fields = ('title',)

    def perform_create(self, serializer):
        serializer.save(seller=self.request.user)


class MyListingRetrieveUpdateDestroyAPIView(
    MyListingQuerysetMixin, RetrieveUpdateDestroyAPIView
):
    serializer_class = MyListingSerializer
    http_method_names = ('get', 'patch', 'delete', 'head', 'options')


class MyListingImageCreateAPIView(CreateAPIView):
    serializer_class = ListingImageSerializer

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.listing = get_object_or_404(
            Listing.objects.filter(seller_id=request.user.pk),
            pk=kwargs['listing_pk'],
        )

    def perform_create(self, serializer):
        serializer.save(listing=self.listing)


class MyListingImageUpdateDestroyAPIView(RetrieveUpdateDestroyAPIView):
    serializer_class = ListingImagePositionSerializer
    http_method_names = ('patch', 'delete', 'head', 'options')

    def get_queryset(self):
        return ListingImage.objects.filter(
            listing_id=self.kwargs.get('listing_pk'),
            listing__seller_id=self.request.user.pk,
        )
