from django.shortcuts import get_object_or_404
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import SearchFilter
from rest_framework.generics import (
    CreateAPIView,
    ListAPIView,
    ListCreateAPIView,
    RetrieveAPIView,
    RetrieveUpdateDestroyAPIView,
)
from rest_framework.permissions import AllowAny

from core.filters import StableOrderingFilter
from products.filters import MyProductFilter, ProductFilter
from products.models import Category, Product, ProductImage
from products.serializers import (
    CategorySerializer,
    MyProductSerializer,
    ProductDetailSerializer,
    ProductImagePositionSerializer,
    ProductImageSerializer,
    ProductListSerializer,
)


class CategoryListAPIView(ListAPIView):
    queryset = Category.objects.order_by('name')
    serializer_class = CategorySerializer
    permission_classes = (AllowAny,)
    pagination_class = None


class ProductListAPIView(ListAPIView):
    queryset = Product.objects.browsable().with_card_relations()
    serializer_class = ProductListSerializer
    permission_classes = (AllowAny,)
    filter_backends = (DjangoFilterBackend, SearchFilter, StableOrderingFilter)
    filterset_class = ProductFilter
    search_fields = ('title', 'description')
    ordering_fields = ('price', 'created_at')
    ordering = ('-created_at',)

    def get_queryset(self):
        return super().get_queryset().with_wishlisted(self.request.user)


class ProductRetrieveAPIView(RetrieveAPIView):
    queryset = Product.objects.viewable().with_card_relations()
    serializer_class = ProductDetailSerializer
    permission_classes = (AllowAny,)

    def get_queryset(self):
        return super().get_queryset().with_wishlisted(self.request.user)


class MyProductQuerysetMixin:
    def get_queryset(self):
        return (
            Product.objects.filter(seller_id=self.request.user.pk)
            .select_related('category')
            .with_images()
            .order_by('-created_at')
        )


class MyProductListCreateAPIView(MyProductQuerysetMixin, ListCreateAPIView):
    serializer_class = MyProductSerializer
    filter_backends = (DjangoFilterBackend, SearchFilter)
    filterset_class = MyProductFilter
    search_fields = ('title',)

    def perform_create(self, serializer):
        serializer.save(seller=self.request.user)


class MyProductRetrieveUpdateDestroyAPIView(
    MyProductQuerysetMixin, RetrieveUpdateDestroyAPIView
):
    serializer_class = MyProductSerializer
    http_method_names = ('get', 'patch', 'delete', 'head', 'options')


class MyProductImageCreateAPIView(CreateAPIView):
    serializer_class = ProductImageSerializer

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.product = get_object_or_404(
            Product.objects.filter(seller_id=request.user.pk),
            pk=kwargs['product_pk'],
        )

    def perform_create(self, serializer):
        serializer.save(product=self.product)


class MyProductImageUpdateDestroyAPIView(RetrieveUpdateDestroyAPIView):
    serializer_class = ProductImagePositionSerializer
    http_method_names = ('patch', 'delete', 'head', 'options')

    def get_queryset(self):
        return ProductImage.objects.filter(
            product_id=self.kwargs.get('product_pk'),
            product__seller_id=self.request.user.pk,
        )
