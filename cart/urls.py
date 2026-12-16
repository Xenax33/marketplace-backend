from django.urls import path

from cart.views import (
    CartItemCreateAPIView,
    CartItemUpdateDestroyAPIView,
    CartRetrieveAPIView,
)

urlpatterns = [
    path('', CartRetrieveAPIView.as_view(), name='cart_detail'),
    path(
        'items/',
        CartItemCreateAPIView.as_view(),
        name='cart_item_create',
    ),
    path(
        'items/<int:pk>/',
        CartItemUpdateDestroyAPIView.as_view(),
        name='cart_item_detail',
    ),
]
