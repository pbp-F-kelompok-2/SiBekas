from django.db.models import Q
from rest_framework import generics, permissions, status
from rest_framework.response import Response

from .models import Category, Product
from .serializers import (
    CategorySerializer,
    ProductFilterSerializer,
    ProductSerializer,
    ProductWriteSerializer,
)


class IsSellerOrReadOnly(permissions.BasePermission):
    """GET bebas; POST butuh login; PATCH/DELETE hanya oleh penjualnya."""

    def has_permission(self, request, view):
        return request.method in permissions.SAFE_METHODS or request.user.is_authenticated

    def has_object_permission(self, request, view, obj):
        return request.method in permissions.SAFE_METHODS or obj.seller_id == request.user.id


class ProductWriteMixin:
    def get_serializer_class(self):
        if self.request.method in permissions.SAFE_METHODS:
            return ProductSerializer
        return ProductWriteSerializer

    def _respond_with_full(self, instance, status_code):
        return Response(ProductSerializer(instance).data, status=status_code)


class ProductListAPI(ProductWriteMixin, generics.ListCreateAPIView):
    permission_classes = [IsSellerOrReadOnly]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        product = serializer.save(seller=request.user)
        return self._respond_with_full(product, status.HTTP_201_CREATED)

    def get_queryset(self):
        filters = ProductFilterSerializer(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        values = filters.validated_data
        products = Product.objects.select_related("category", "seller").prefetch_related("images")
        if values.get("q"):
            products = products.filter(Q(name__icontains=values["q"]) | Q(description__icontains=values["q"]))
        for parameter, field in [("category", "category__slug"), ("condition", "condition"),
                                 ("min_price", "price__gte"), ("max_price", "price__lte")]:
            val = values.get(parameter)
            if parameter in values and val is not None and val != "": 
                products = products.filter(**{field: values[parameter]})
        ordering = []
        sort = values.get("sort")
        if sort in ("price_asc", "cheap"):
            ordering.append("price")
        elif sort in ("price_desc", "expensive"):
            ordering.append("-price")
        oldest = values.get("date") == "oldest"
        ordering.append("created_at" if oldest else "-created_at")
        ordering.append("pk" if oldest else "-pk")
        return products.order_by(*ordering)


class ProductDetailAPI(ProductWriteMixin, generics.RetrieveUpdateDestroyAPIView):
    queryset = Product.objects.select_related("category", "seller").prefetch_related("images")
    permission_classes = [IsSellerOrReadOnly]

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        serializer = self.get_serializer(self.get_object(), data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        product = serializer.save()
        return self._respond_with_full(product, status.HTTP_200_OK)


class CategoryListAPI(generics.ListAPIView):
    queryset = Category.objects.order_by("name", "pk")
    serializer_class = CategorySerializer
    permission_classes = [permissions.AllowAny]
