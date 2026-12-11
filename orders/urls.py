from django.urls import path

from orders.views import (
    BuyerOrderListAPIView,
    BuyerOrderRetrieveAPIView,
    CheckoutAPIView,
    SellerOrderListAPIView,
    SellerOrderRetrieveAPIView,
)

urlpatterns = [
    path('checkout/', CheckoutAPIView.as_view(), name='checkout'),
    path('orders/', BuyerOrderListAPIView.as_view(), name='order_list'),
    path(
        'orders/<int:pk>/',
        BuyerOrderRetrieveAPIView.as_view(),
        name='order_detail',
    ),
    path('sales/', SellerOrderListAPIView.as_view(), name='sale_list'),
    path(
        'sales/<int:pk>/',
        SellerOrderRetrieveAPIView.as_view(),
        name='sale_detail',
    ),
]
