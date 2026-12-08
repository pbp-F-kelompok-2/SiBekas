from django.db.models import BigIntegerField, F, Sum
from rest_framework import generics, serializers
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from product.models import Product

from .models import Order, OrderItem
from .serializers import ACTIVE_STATUSES, OrderDetailSerializer, OrderSerializer, allowed_actions
from .services import OrderError, change_status


class OrderRoleSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=["buyer", "seller", "staff"], default="buyer")


class OrderQuerySerializer(OrderRoleSerializer):
    status = serializers.ChoiceField(
        choices=[*Order.Status.values, "active"], required=False
    )


class OrderActionSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=["cancel", "ship", "complete", "pay"])
    tracking_number = serializers.CharField(max_length=100, allow_blank=True, default="")


class ScopedOrders:
    permission_classes = [IsAuthenticated]
    query_serializer_class = OrderRoleSerializer

    def get_filters(self):
        query = self.query_serializer_class(data=self.request.query_params)
        query.is_valid(raise_exception=True)
        return query.validated_data

    def get_queryset(self):
        filters = self.get_filters()
        user = self.request.user
        orders = Order.objects.prefetch_related("items")
        if filters["role"] == "seller":
            orders = orders.filter(items__seller=user).distinct()
        elif filters["role"] == "staff":
            if not user.is_staff:
                raise PermissionDenied("Hanya petugas yang dapat melihat antrean kampus.")
            orders = orders.filter(delivery_method=Order.DeliveryMethod.PICKUP)
        else:
            orders = orders.filter(buyer=user)

        selected_status = filters.get("status")
        if selected_status == "active":
            orders = orders.filter(status__in=ACTIVE_STATUSES)
        elif selected_status:
            orders = orders.filter(status=selected_status)
        return orders.order_by("-created_at", "-pk")

    def get_serializer_context(self):
        return {**super().get_serializer_context(), "role": self.get_filters()["role"]}


class MyOrderListAPI(ScopedOrders, generics.ListAPIView):
    serializer_class = OrderSerializer
    query_serializer_class = OrderQuerySerializer


class MyOrderDetailAPI(ScopedOrders, generics.RetrieveAPIView):
    serializer_class = OrderDetailSerializer

    def get_queryset(self):
        return super().get_queryset().prefetch_related("events")


class MyOrderActionAPI(ScopedOrders, generics.GenericAPIView):
    serializer_class = OrderDetailSerializer

    def post(self, request, *args, **kwargs):
        order = self.get_object()
        serializer = OrderActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        action = data["action"]
        role = self.get_filters()["role"]
        if action not in allowed_actions(order, role):
            raise ValidationError({"detail": "Aksi ini tidak tersedia untuk status atau peranmu."})
        if action == "ship" and order.delivery_method == Order.DeliveryMethod.COURIER:
            if not data["tracking_number"]:
                raise ValidationError({"detail": "Masukkan nomor resi pengiriman."})
        try:
            updated = change_status(order.pk, request.user, **data)
        except OrderError as error:
            raise ValidationError({"detail": str(error)}) from error
        return Response(self.get_serializer(updated).data)


class SellerDashboardAPI(generics.GenericAPIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        orders = Order.objects.filter(items__seller=request.user).distinct()
        revenue = OrderItem.objects.filter(
            seller=request.user, order__status=Order.Status.COMPLETED
        ).aggregate(total=Sum(F("quantity") * F("unit_price"), output_field=BigIntegerField()))
        return Response({
            "active_listings": Product.objects.filter(seller=request.user, stock__gt=0).count(),
            "active_orders": orders.filter(status__in=ACTIVE_STATUSES).count(),
            "completed_orders": orders.filter(status=Order.Status.COMPLETED).count(),
            "revenue": revenue["total"] or 0,
        })
