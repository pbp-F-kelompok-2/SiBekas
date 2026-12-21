from django.contrib.auth import authenticate
from rest_framework import generics, permissions, serializers, status
from rest_framework.authtoken.models import Token
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from django.shortcuts import get_object_or_404
from rest_framework.permissions import AllowAny, IsAuthenticated

from product.models import Product
from product.serializers import ProductSerializer
from .models import Profile, Favorite
from .serializers import ProfileSerializer, RegisterSerializer
from .forms import RegisterForm, ProfileForm
from django.db import transaction
from django.db.models.deletion import ProtectedError

class LoginSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=1024)


class LoginAPI(APIView):
    authentication_classes = []
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "mobile_login"

    def post(self, request):
        data = LoginSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        user = authenticate(request=request, **data.validated_data)
        if user is None:
            return Response({"detail": "Username atau kata sandi salah."}, status=status.HTTP_400_BAD_REQUEST)
        token, _ = Token.objects.get_or_create(user=user)
        profile, _ = Profile.objects.get_or_create(user=user)
        return Response({"token": token.key, "profile": ProfileSerializer(profile).data})


class LogoutAPI(APIView):
    def post(self, request):
        Token.objects.filter(user=request.user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MyProfileAPI(generics.RetrieveUpdateAPIView):
    serializer_class = ProfileSerializer
    http_method_names = ["get", "patch", "head", "options"]

    def get_object(self):
        profile, _ = Profile.objects.get_or_create(user=self.request.user)
        return profile


class FavoriteListAPI(generics.ListAPIView):
    serializer_class = ProductSerializer

    def get_queryset(self):
        return Product.objects.filter(favorited_by__user=self.request.user).select_related(
            "seller", "category"
        ).prefetch_related("images").order_by("-favorited_by__created_at", "-pk")


class RegisterAPIView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    # Kalau login memakai throttle, pasang yang sama di sini.

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            user = serializer.save()
            token, _ = Token.objects.get_or_create(user=user)
        return Response(
            {"token": token.key, "profile": ProfileSerializer(user.profile).data},
            status=status.HTTP_201_CREATED,
        )

class FavoriteAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, product_id):
        product = get_object_or_404(Product, pk=product_id)
        _, created = Favorite.objects.get_or_create(user=request.user, product=product)
        return Response(
            {"product_id": product.id, "favorited": True},
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    def delete(self, request, product_id):
        Favorite.objects.filter(user=request.user, product_id=product_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

class DeleteAccountAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request):
        try:
            request.user.delete()
        except ProtectedError:
            return Response(
                {"detail": "Akun memiliki riwayat pesanan dan belum dapat dihapus. Riwayat transaksi tetap disimpan."},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)