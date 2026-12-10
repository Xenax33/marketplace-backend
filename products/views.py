from django.shortcuts import get_object_or_404
from rest_framework.generics import (
    CreateAPIView,
    ListAPIView,
    ListCreateAPIView,
    RetrieveAPIView,
    RetrieveUpdateDestroyAPIView,
)
from rest_framework.permissions import AllowAny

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
    queryset = (
        Product.objects.browsable()
        .with_card_relations()
        .order_by('-created_at')
    )
    serializer_class = ProductListSerializer
    permission_classes = (AllowAny,)


class ProductRetrieveAPIView(RetrieveAPIView):
    queryset = Product.objects.viewable().with_card_relations()
    serializer_class = ProductDetailSerializer
    permission_classes = (AllowAny,)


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

    def perform_create(self, serializer):
        serializer.save(seller=self.request.user)


class MyProductRetrieveUpdateDestroyAPIView(
    MyProductQuerysetMixin, RetrieveUpdateDestroyAPIView
):
    serializer_class = MyProductSerializer
    http_method_names = ('get', 'patch', 'delete', 'head', 'options')


class MyProductImageCreateAPIView(CreateAPIView):
    serializer_class = ProductImageSerializer

    def perform_create(self, serializer):
        product = get_object_or_404(
            Product.objects.filter(seller_id=self.request.user.pk),
            pk=self.kwargs['product_pk'],
        )
        serializer.save(product=product)


class MyProductImageUpdateDestroyAPIView(RetrieveUpdateDestroyAPIView):
    serializer_class = ProductImagePositionSerializer
    http_method_names = ('patch', 'delete', 'head', 'options')

    def get_queryset(self):
        return ProductImage.objects.filter(
            product_id=self.kwargs.get('product_pk'),
            product__seller_id=self.request.user.pk,
        )
