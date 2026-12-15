from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.generics import CreateAPIView, GenericAPIView
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework_simplejwt.views import TokenViewBase

from users.models import OTP
from users.serializers import (
    DetailSerializer,
    LoginSerializer,
    LoginVerifySerializer,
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
