from django.db.models import Avg, Count, Q
from django.http import Http404
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.generics import (
    CreateAPIView,
    GenericAPIView,
    RetrieveAPIView,
    RetrieveUpdateDestroyAPIView,
)
from rest_framework.mixins import CreateModelMixin
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework_simplejwt.views import TokenViewBase

from users.models import OTP, User
from users.serializers import (
    AddressSerializer,
    DetailSerializer,
    LoginSerializer,
    LoginVerifySerializer,
    MeSerializer,
    PublicProfileWithRatingSerializer,
    SignupSerializer,
    SignupVerifySerializer,
)

PUBLISHED_REVIEW = Q(
    sales__deleted_at__isnull=True, sales__reviews__deleted_at__isnull=True
)


class SignupAPIView(CreateAPIView):
    serializer_class = SignupSerializer
    permission_classes = (AllowAny,)


class SignupVerifyAPIView(TokenViewBase):
    serializer_class = SignupVerifySerializer


class LoginAPIView(GenericAPIView):
    serializer_class = LoginSerializer
    permission_classes = (AllowAny,)

    @extend_schema(responses=DetailSerializer)
    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        OTP.objects.issue(
            serializer.validated_data['email'], OTP.Purpose.LOGIN
        )
        return Response(
            {'detail': 'Verification code sent.'}, status=status.HTTP_200_OK
        )


class LoginVerifyAPIView(TokenViewBase):
    serializer_class = LoginVerifySerializer


class MeAPIView(RetrieveUpdateDestroyAPIView):
    serializer_class = MeSerializer
    http_method_names = ('get', 'patch', 'delete', 'head', 'options')

    def get_object(self):
        return self.request.user

    def perform_destroy(self, instance):
        instance.delete_account()


class PublicProfileAPIView(RetrieveAPIView):
    queryset = User.objects.filter(
        is_active=True, email_verified_at__isnull=False
    ).annotate(
        rating_average=Avg('sales__reviews__rating', filter=PUBLISHED_REVIEW),
        rating_count=Count('sales__reviews', filter=PUBLISHED_REVIEW),
    )
    serializer_class = PublicProfileWithRatingSerializer
    permission_classes = (AllowAny,)
    lookup_field = 'username'


class MeAddressAPIView(CreateModelMixin, RetrieveUpdateDestroyAPIView):
    serializer_class = AddressSerializer
    http_method_names = ('get', 'post', 'patch', 'delete', 'head', 'options')

    def get_object(self):
        address = self.request.user.addresses.first()
        if address is None:
            raise Http404
        return address

    def post(self, request, *args, **kwargs):
        return self.create(request, *args, **kwargs)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)
