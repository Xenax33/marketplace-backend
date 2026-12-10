from rest_framework.generics import (
    CreateAPIView,
    RetrieveAPIView,
    RetrieveUpdateDestroyAPIView,
)

from cart.models import CartItem
from cart.serializers import (
    CartItemCreateSerializer,
    CartItemSerializer,
    CartSerializer,
)
from cart.services import get_cart


class CartRetrieveAPIView(RetrieveAPIView):
    serializer_class = CartSerializer

    def get_object(self):
        return get_cart(self.request.user)


class CartItemCreateAPIView(CreateAPIView):
    serializer_class = CartItemCreateSerializer

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class CartItemUpdateDestroyAPIView(RetrieveUpdateDestroyAPIView):
    serializer_class = CartItemSerializer
    http_method_names = ('patch', 'delete', 'head', 'options')

    def get_queryset(self):
        return CartItem.objects.filter(
            user_id=self.request.user.pk
        ).with_listing_details()
