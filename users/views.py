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
from rest_framework_simplejwt.views import TokenViewBase

from users.models import OTP, User
from users.serializers import (
    AddressSerializer,
    DetailSerializer,
    LoginSerializer,
    LoginVerifySerializer,
    MyProfileSerializer,
    PublicProfileSerializer,
    SignupSerializer,
    SignupVerifySerializer,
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
            serializer.validated_data['phone_number'], OTP.Purpose.LOGIN
        )
        return Response(
            {'detail': 'Verification code sent.'}, status=status.HTTP_200_OK
        )


class LoginVerifyAPIView(TokenViewBase):
    serializer_class = LoginVerifySerializer


class MyProfileAPIView(RetrieveUpdateDestroyAPIView):
    serializer_class = MyProfileSerializer
    http_method_names = ('get', 'patch', 'delete', 'head', 'options')

    def get_object(self):
        return self.request.user


class PublicProfileAPIView(RetrieveAPIView):
    queryset = User.objects.filter(
        is_active=True, phone_verified_at__isnull=False
    )
    serializer_class = PublicProfileSerializer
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
