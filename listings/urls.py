from django.urls import path

from listings.views import (
    CategoryListAPIView,
    ListingListAPIView,
    ListingRetrieveAPIView,
    MyListingImageCreateAPIView,
    MyListingImageUpdateDestroyAPIView,
    MyListingListCreateAPIView,
    MyListingRetrieveUpdateDestroyAPIView,
)

urlpatterns = [
    path(
        'categories/',
        CategoryListAPIView.as_view(),
        name='category_list',
    ),
    path('listings/', ListingListAPIView.as_view(), name='listing_list'),
    path(
        'listings/<int:pk>/',
        ListingRetrieveAPIView.as_view(),
        name='listing_detail',
    ),
    path(
        'my-listings/',
        MyListingListCreateAPIView.as_view(),
        name='my_listing_list_create',
    ),
    path(
        'my-listings/<int:pk>/',
        MyListingRetrieveUpdateDestroyAPIView.as_view(),
        name='my_listing_detail',
    ),
    path(
        'my-listings/<int:listing_pk>/images/',
        MyListingImageCreateAPIView.as_view(),
        name='my_listing_image_create',
    ),
    path(
        'my-listings/<int:listing_pk>/images/<int:pk>/',
        MyListingImageUpdateDestroyAPIView.as_view(),
        name='my_listing_image_detail',
    ),
]
