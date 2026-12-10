from django.urls import path

from products.views import (
    CategoryListAPIView,
    MyProductImageCreateAPIView,
    MyProductImageUpdateDestroyAPIView,
    MyProductListCreateAPIView,
    MyProductRetrieveUpdateDestroyAPIView,
    ProductListAPIView,
    ProductRetrieveAPIView,
)

urlpatterns = [
    path(
        'categories/',
        CategoryListAPIView.as_view(),
        name='category_list',
    ),
    path('products/', ProductListAPIView.as_view(), name='product_list'),
    path(
        'products/<int:pk>/',
        ProductRetrieveAPIView.as_view(),
        name='product_detail',
    ),
    path(
        'my-products/',
        MyProductListCreateAPIView.as_view(),
        name='my_product_list_create',
    ),
    path(
        'my-products/<int:pk>/',
        MyProductRetrieveUpdateDestroyAPIView.as_view(),
        name='my_product_detail',
    ),
    path(
        'my-products/<int:product_pk>/images/',
        MyProductImageCreateAPIView.as_view(),
        name='my_product_image_create',
    ),
    path(
        'my-products/<int:product_pk>/images/<int:pk>/',
        MyProductImageUpdateDestroyAPIView.as_view(),
        name='my_product_image_detail',
    ),
]
