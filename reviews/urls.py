from django.urls import path

from reviews.views import OrderReviewCreateAPIView, SellerReviewListAPIView

urlpatterns = [
    path(
        'orders/<int:order_pk>/review/',
        OrderReviewCreateAPIView.as_view(),
        name='order_review_create',
    ),
    path(
        'users/<str:username>/reviews/',
        SellerReviewListAPIView.as_view(),
        name='seller_review_list',
    ),
]
