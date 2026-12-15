from django.shortcuts import get_object_or_404
from rest_framework.generics import (
    CreateAPIView,
    ListAPIView,
    ListCreateAPIView,
    RetrieveAPIView,
    RetrieveUpdateDestroyAPIView,
)
from rest_framework.permissions import AllowAny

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
    queryset = (
        Listing.objects.browsable()
        .with_card_relations()
        .order_by('-created_at')
    )
    serializer_class = ListingListSerializer
    permission_classes = (AllowAny,)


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

    def perform_create(self, serializer):
        serializer.save(seller=self.request.user)


class MyListingRetrieveUpdateDestroyAPIView(
    MyListingQuerysetMixin, RetrieveUpdateDestroyAPIView
):
    serializer_class = MyListingSerializer
    http_method_names = ('get', 'patch', 'delete', 'head', 'options')


class MyListingImageCreateAPIView(CreateAPIView):
    serializer_class = ListingImageSerializer

    def perform_create(self, serializer):
        listing = get_object_or_404(
            Listing.objects.filter(seller_id=self.request.user.pk),
            pk=self.kwargs['listing_pk'],
        )
        serializer.save(listing=listing)


class MyListingImageUpdateDestroyAPIView(RetrieveUpdateDestroyAPIView):
    serializer_class = ListingImagePositionSerializer
    http_method_names = ('patch', 'delete', 'head', 'options')

    def get_queryset(self):
        return ListingImage.objects.filter(
            listing_id=self.kwargs.get('listing_pk'),
            listing__seller_id=self.request.user.pk,
        )
