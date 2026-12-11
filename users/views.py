from django.db.models import Avg, Count, Q
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.generics import (
    CreateAPIView,
    GenericAPIView,
    ListCreateAPIView,
    RetrieveAPIView,
    RetrieveUpdateDestroyAPIView,
)
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from users import services
from users.models import User
from users.serializers import (
    AddressSerializer,
    DetailSerializer,
    LoginSerializer,
    MyProfileSerializer,
    OTPVerifySerializer,
    PublicProfileWithRatingSerializer,
    SignupSerializer,
    TokenPairSerializer,
)

PUBLISHED_REVIEW = Q(
    sales__deleted_at__isnull=True, sales__reviews__deleted_at__isnull=True
)


class SignupAPIView(CreateAPIView):
    serializer_class = SignupSerializer
    permission_classes = (AllowAny,)


class SignupVerifyAPIView(GenericAPIView):
    serializer_class = OTPVerifySerializer
    permission_classes = (AllowAny,)

    @extend_schema(responses=TokenPairSerializer)
    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        tokens = services.verify_signup(**serializer.validated_data)
        return Response(tokens, status=status.HTTP_200_OK)


class LoginAPIView(GenericAPIView):
    serializer_class = LoginSerializer
    permission_classes = (AllowAny,)

    @extend_schema(responses=DetailSerializer)
    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.request_login_otp(**serializer.validated_data)
        return Response(
            {'detail': 'Verification code sent.'}, status=status.HTTP_200_OK
        )


class LoginVerifyAPIView(GenericAPIView):
    serializer_class = OTPVerifySerializer
    permission_classes = (AllowAny,)

    @extend_schema(responses=TokenPairSerializer)
    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        tokens = services.verify_login(**serializer.validated_data)
        return Response(tokens, status=status.HTTP_200_OK)


class MyProfileAPIView(RetrieveUpdateDestroyAPIView):
    serializer_class = MyProfileSerializer
    http_method_names = ('get', 'patch', 'delete', 'head', 'options')

    def get_object(self):
        return self.request.user

    def perform_destroy(self, instance):
        services.delete_account(instance)


class PublicProfileAPIView(RetrieveAPIView):
    queryset = User.objects.filter(
        is_active=True, phone_verified_at__isnull=False
    ).annotate(
        rating_average=Avg('sales__reviews__rating', filter=PUBLISHED_REVIEW),
        rating_count=Count('sales__reviews', filter=PUBLISHED_REVIEW),
    )
    serializer_class = PublicProfileWithRatingSerializer
    permission_classes = (AllowAny,)
    lookup_field = 'username'


class AddressListCreateAPIView(ListCreateAPIView):
    serializer_class = AddressSerializer

    def get_queryset(self):
        return self.request.user.addresses.order_by(
            '-is_default', '-created_at'
        )

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class AddressRetrieveUpdateDestroyAPIView(RetrieveUpdateDestroyAPIView):
    serializer_class = AddressSerializer
    http_method_names = ('get', 'patch', 'delete', 'head', 'options')

    def get_queryset(self):
        return self.request.user.addresses.all()
