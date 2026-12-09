from django.db.models import Avg, Count
from rest_framework import generics, permissions, serializers
from rest_framework.exceptions import NotAuthenticated, PermissionDenied
from rest_framework.response import Response

from order.models import Order, OrderItem
from product.models import Product

from .models import Review
from .serializers import ReviewSerializer, ReviewWriteSerializer


class ReviewQuerySerializer(serializers.Serializer):
    product = serializers.IntegerField(min_value=1, required=False)
    mine = serializers.BooleanField(default=False)


class ReviewListAPI(generics.ListAPIView):
    serializer_class = ReviewSerializer
    permission_classes = [permissions.AllowAny]

    def get_queryset(self):
        query = ReviewQuerySerializer(data=self.request.query_params)
        query.is_valid(raise_exception=True)
        values = query.validated_data

        reviews = Review.objects.select_related("user", "product")

        if values["mine"]:
            if not self.request.user.is_authenticated:
                raise NotAuthenticated("Masuk untuk melihat ulasanmu.")
            reviews = reviews.filter(user=self.request.user)

        if "product" in values:
            reviews = reviews.filter(product_id=values["product"])

        return reviews.order_by("-created_at", "-pk")
    

class EligibleReviewListAPI(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]

    def list(self, request, *args, **kwargs):
        reviewed_ids = Review.objects.filter(
            user=request.user
        ).values_list("product_id", flat=True)

        products = Product.objects.filter(
            order_items__order__buyer=request.user,
            order_items__order__status=Order.Status.COMPLETED,
        ).exclude(
            pk__in=reviewed_ids
        ).distinct().order_by("name")

        data = [
            {
                "id": product.pk,
                "name": product.name,
            }
            for product in products
        ]

        return Response({
            "results": data,
            "next": None,
        })


class ReviewCreateAPI(generics.CreateAPIView):
    serializer_class = ReviewWriteSerializer
    permission_classes = [permissions.IsAuthenticated]

    def perform_create(self, serializer):
        product = serializer.validated_data["product"]

        purchased = OrderItem.objects.filter(
            order__buyer=self.request.user,
            order__status=Order.Status.COMPLETED,
            product=product,
        ).exists()

        if not purchased:
            raise PermissionDenied(
                "Kamu hanya bisa mengulas produk dari pesanan yang sudah selesai."
            )

        if Review.objects.filter(
            user=self.request.user,
            product=product,
        ).exists():
            raise serializers.ValidationError(
                {"product_id": "Kamu sudah memberikan ulasan untuk produk ini."}
            )

        serializer.save(user=self.request.user)


class ReviewDetailAPI(generics.RetrieveUpdateDestroyAPIView):
    queryset = Review.objects.select_related("user", "product")
    serializer_class = ReviewWriteSerializer
    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ["get", "patch", "delete", "head", "options"]

    def get_object(self):
        review = super().get_object()

        if review.user != self.request.user:
            raise PermissionDenied(
                "Kamu tidak memiliki izin untuk mengubah ulasan ini."
            )

        return review

    def get_serializer_class(self):
        if self.request.method == "GET":
            return ReviewSerializer
        return ReviewWriteSerializer

    def perform_update(self, serializer):
        serializer.save(edited=True)


class ReviewSummaryAPI(generics.GenericAPIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request, *args, **kwargs):
        product_id = request.query_params.get("product")

        if not product_id:
            raise serializers.ValidationError(
                {"product": "ID produk wajib diisi."}
            )

        try:
            product_id = int(product_id)
            if product_id < 1:
                raise ValueError
        except (TypeError, ValueError):
            raise serializers.ValidationError(
                {"product": "ID produk tidak valid."}
            )

        if not Product.objects.filter(pk=product_id).exists():
            raise serializers.ValidationError(
                {"product": "Produk tidak ditemukan."}
            )

        summary = Review.objects.filter(
            product_id=product_id
        ).aggregate(
            average_rating=Avg("rating"),
            total_reviews=Count("id"),
        )

        return Response({
            "product_id": product_id,
            "average_rating": summary["average_rating"],
            "total_reviews": summary["total_reviews"],
        })