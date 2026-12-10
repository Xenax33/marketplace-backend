from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.generics import CreateAPIView, GenericAPIView
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from users import services
from users.serializers import (
    DetailSerializer,
    LoginSerializer,
    OTPVerifySerializer,
    SignupSerializer,
    TokenPairSerializer,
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
