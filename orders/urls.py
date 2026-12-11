from django.urls import path

from orders.views import (
    BuyerOrderListAPIView,
    BuyerOrderRetrieveUpdateAPIView,
    CheckoutAPIView,
    SellerOrderListAPIView,
    SellerOrderRetrieveUpdateAPIView,
)

urlpatterns = [
    path('checkout/', CheckoutAPIView.as_view(), name='checkout'),
    path('orders/', BuyerOrderListAPIView.as_view(), name='order_list'),
    path(
        'orders/<int:pk>/',
        BuyerOrderRetrieveUpdateAPIView.as_view(),
        name='order_detail',
    ),
    path('sales/', SellerOrderListAPIView.as_view(), name='sale_list'),
    path(
        'sales/<int:pk>/',
        SellerOrderRetrieveUpdateAPIView.as_view(),
        name='sale_detail',
    ),
]
