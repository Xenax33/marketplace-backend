from django.urls import path

from cart.views import (
    CartItemCreateAPIView,
    CartItemUpdateDestroyAPIView,
    CartRetrieveAPIView,
)

urlpatterns = [
    path('cart/', CartRetrieveAPIView.as_view(), name='cart_detail'),
    path(
        'cart/items/',
        CartItemCreateAPIView.as_view(),
        name='cart_item_create',
    ),
    path(
        'cart/items/<int:pk>/',
        CartItemUpdateDestroyAPIView.as_view(),
        name='cart_item_detail',
    ),
]
