from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.generics import (
    GenericAPIView,
    ListAPIView,
    RetrieveAPIView,
)
from rest_framework.response import Response

from orders.models import Order
from orders.serializers import (
    CheckoutResponseSerializer,
    CheckoutSerializer,
    OrderDetailSerializer,
    OrderListSerializer,
)


class CheckoutAPIView(GenericAPIView):
    serializer_class = CheckoutSerializer

    @extend_schema(responses={201: CheckoutResponseSerializer})
    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        orders = Order.objects.checkout(
            buyer=request.user, **serializer.validated_data
        )
        detailed_orders = Order.objects.for_detail().filter(
            pk__in=[order.pk for order in orders]
        )
        response = CheckoutResponseSerializer(
            {'orders': detailed_orders.order_by('pk')},
            context=self.get_serializer_context(),
        )
        return Response(response.data, status=status.HTTP_201_CREATED)


class BuyerOrderListAPIView(ListAPIView):
    serializer_class = OrderListSerializer

    def get_queryset(self):
        return (
            Order.objects.filter(buyer_id=self.request.user.pk)
            .for_list()
            .order_by('-created_at')
        )


class BuyerOrderRetrieveAPIView(RetrieveAPIView):
    serializer_class = OrderDetailSerializer

    def get_queryset(self):
        return Order.objects.filter(buyer_id=self.request.user.pk).for_detail()


class SellerOrderListAPIView(ListAPIView):
    serializer_class = OrderListSerializer

    def get_queryset(self):
        return (
            Order.objects.filter(seller_id=self.request.user.pk)
            .for_list()
            .order_by('-created_at')
        )


class SellerOrderRetrieveAPIView(RetrieveAPIView):
    serializer_class = OrderDetailSerializer

    def get_queryset(self):
        return Order.objects.filter(
            seller_id=self.request.user.pk
        ).for_detail()
