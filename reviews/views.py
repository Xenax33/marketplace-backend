from django.shortcuts import get_object_or_404
from rest_framework.generics import CreateAPIView, ListAPIView
from rest_framework.permissions import AllowAny

from orders.models import Order
from reviews.models import Review
from reviews.serializers import ReviewSerializer
from users.models import User


class OrderReviewCreateAPIView(CreateAPIView):
    serializer_class = ReviewSerializer

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.order = get_object_or_404(
            Order.objects.filter(buyer_id=request.user.pk),
            pk=kwargs['order_pk'],
        )

    def perform_create(self, serializer):
        serializer.save(order=self.order)


class SellerReviewListAPIView(ListAPIView):
    queryset = Review.objects.none()
    serializer_class = ReviewSerializer
    permission_classes = (AllowAny,)

    def get_queryset(self):
        seller = get_object_or_404(
            User.objects.filter(
                is_active=True, phone_verified_at__isnull=False
            ),
            username=self.kwargs['username'],
        )
        return (
            Review.objects.filter(
                order__seller_id=seller.pk, order__deleted_at__isnull=True
            )
            .select_related('order__buyer')
            .order_by('-created_at', '-pk')
        )
