from django.urls import path

from reviews.views import OrderReviewCreateAPIView, SellerReviewListAPIView

urlpatterns = [
    path(
        'orders/<int:order_pk>/',
        OrderReviewCreateAPIView.as_view(),
        name='order_review_create',
    ),
    path(
        'sellers/<str:username>/',
        SellerReviewListAPIView.as_view(),
        name='seller_review_list',
    ),
]
