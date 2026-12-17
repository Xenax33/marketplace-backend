from django.urls import path

from wishlist.views import (
    WishlistItemDestroyAPIView,
    WishlistItemListCreateAPIView,
)

urlpatterns = [
    path(
        '',
        WishlistItemListCreateAPIView.as_view(),
        name='wishlist_item_list_create',
    ),
    path(
        '<int:product_pk>/',
        WishlistItemDestroyAPIView.as_view(),
        name='wishlist_item_destroy',
    ),
]
