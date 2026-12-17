from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework.generics import DestroyAPIView, ListCreateAPIView

from wishlist.models import WishlistItem
from wishlist.serializers import (
    WishlistItemCreateSerializer,
    WishlistItemSerializer,
)


@extend_schema_view(
    post=extend_schema(responses={201: WishlistItemSerializer})
)
class WishlistItemListCreateAPIView(ListCreateAPIView):
    def get_queryset(self):
        return (
            WishlistItem.objects.filter(user_id=self.request.user.pk)
            .with_product_details()
            .order_by('-created_at', '-pk')
        )

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return WishlistItemCreateSerializer
        return WishlistItemSerializer


class WishlistItemDestroyAPIView(DestroyAPIView):
    serializer_class = WishlistItemSerializer
    lookup_field = 'product_id'
    lookup_url_kwarg = 'product_pk'

    def get_queryset(self):
        return WishlistItem.objects.filter(user_id=self.request.user.pk)
