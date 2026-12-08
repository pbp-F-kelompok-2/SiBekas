from django.conf import settings
from rest_framework import serializers

from .models import Order, OrderEvent, OrderItem


ACTIVE_STATUSES = (Order.Status.PENDING, Order.Status.PROCESSING, Order.Status.SHIPPED)


def allowed_actions(order, role):
    actions = []
    if order.can_cancel:
        actions.append("cancel")
    if role in {"seller", "staff"} and order.status == Order.Status.PROCESSING:
        actions.append("ship")
    if role == "buyer":
        if order.status == Order.Status.SHIPPED:
            actions.append("complete")
        if (
            order.status == Order.Status.PENDING
            and order.payment_method == Order.PaymentMethod.DEMO
            and settings.ORDER_ENABLE_DEMO_PAYMENT
        ):
            actions.append("pay")
    return actions


class OrderItemSerializer(serializers.ModelSerializer):
    line_total = serializers.IntegerField(read_only=True)

    class Meta:
        model = OrderItem
        fields = [
            "id", "product_id", "product_name", "seller_name", "thumbnail",
            "quantity", "unit_price", "line_total",
        ]
        read_only_fields = fields


class OrderEventSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = OrderEvent
        fields = ["status_display", "description", "created_at"]
        read_only_fields = fields


class OrderSerializer(serializers.ModelSerializer):
    number = serializers.CharField(read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    delivery_method_display = serializers.CharField(source="get_delivery_method_display", read_only=True)
    payment_status_display = serializers.CharField(source="get_payment_status_display", read_only=True)
    items = serializers.SerializerMethodField()
    seller_subtotal = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = [
            "id", "number", "status", "status_display", "delivery_method",
            "delivery_method_display", "subtotal", "shipping_cost", "total",
            "payment_status", "payment_status_display", "tracking_number",
            "created_at", "items", "seller_subtotal",
        ]
        read_only_fields = fields

    def visible_items(self, order):
        items = order.items.all()
        if self.context.get("role") == "seller":
            seller_id = self.context["request"].user.pk
            return [item for item in items if item.seller_id == seller_id]
        return items

    def get_items(self, order):
        return OrderItemSerializer(self.visible_items(order), many=True).data

    def get_seller_subtotal(self, order):
        if self.context.get("role") == "seller":
            return sum(item.line_total for item in self.visible_items(order))
        return None


class OrderDetailSerializer(OrderSerializer):
    payment_method_display = serializers.CharField(source="get_payment_method_display", read_only=True)
    events = OrderEventSerializer(many=True, read_only=True)
    allowed_actions = serializers.SerializerMethodField()

    class Meta(OrderSerializer.Meta):
        fields = OrderSerializer.Meta.fields + [
            "recipient_name", "phone_number", "address", "destination", "notes",
            "shipping_service", "shipping_etd", "payment_method_display", "events",
            "allowed_actions",
        ]
        read_only_fields = fields

    def get_allowed_actions(self, order):
        return allowed_actions(order, self.context.get("role", "buyer"))
