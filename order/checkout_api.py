"""Mobile checkout with server-calculated totals and signed courier rates."""

import json

from django.core import signing
from rest_framework import serializers, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from cart.services import cart_summary

from .models import Order
from .serializers import OrderDetailSerializer
from .services import OrderError, checkout_token, create_order, read_checkout_token
from .shipping import get_shipping_quotes


class CheckoutSelectionSerializer(serializers.Serializer):
    item_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1), allow_empty=False
    )
    delivery_method = serializers.ChoiceField(
        choices=Order.DeliveryMethod.choices, default=Order.DeliveryMethod.PICKUP
    )

    def validate_item_ids(self, item_ids):
        return sorted(set(item_ids))


class CheckoutPreviewSerializer(CheckoutSelectionSerializer):
    destination_postal_code = serializers.RegexField(r"^[0-9]{5}$", required=False)

    def validate(self, data):
        if data["delivery_method"] == Order.DeliveryMethod.COURIER and not data.get(
            "destination_postal_code"
        ):
            raise ValidationError("Masukkan kode pos tujuan dengan 5 digit.")
        return data


class CheckoutSubmitSerializer(CheckoutSelectionSerializer):
    recipient_name = serializers.CharField(max_length=150)
    phone_number = serializers.CharField(max_length=30)
    address = serializers.CharField(max_length=1000)
    notes = serializers.CharField(max_length=500, allow_blank=True, default="")
    checkout_token = serializers.CharField(required=False)
    quote_token = serializers.CharField(required=False)


class RatesUnavailable(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "Tarif kurir sedang tidak tersedia untuk kode pos ini. Periksa kode pos atau coba lagi."


def selected_cart(user, item_ids):
    summary = cart_summary(user, item_ids=item_ids)
    if len(summary["available_items"]) != len(item_ids):
        raise ValidationError(
            {"detail": "Sebagian barang pilihan tidak tersedia. Periksa keranjang kembali."}
        )
    return summary


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def checkout_preview(request):
    serializer = CheckoutPreviewSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    item_ids = data["item_ids"]
    summary = selected_cart(request.user, item_ids)
    token = checkout_token(request.user, summary, item_ids=item_ids)
    quotes = []
    if data["delivery_method"] == Order.DeliveryMethod.COURIER:
        postal_code = data["destination_postal_code"]
        rates = get_shipping_quotes(
            postal_code, summary["weight_grams"], allow_estimates=False
        )
        if not rates:
            raise RatesUnavailable()
        for rate in rates:
            quote = {field: rate[field] for field in ("courier", "service", "cost", "etd")}
            quotes.append(
                {
                    **quote,
                    "token": signing.dumps(
                        {"checkout": token, "postal_code": postal_code, "rate": quote},
                        salt="order.mobile-rate",
                    ),
                }
            )
    items = [
        {
            "name": item["name"],
            "quantity": item["quantity"],
            "line_total": item["price"] * item["quantity"],
        }
        for item in summary["available_items"]
    ]
    return Response({
        "checkout_token": token,
        "subtotal": summary["subtotal"],
        "items": items,
        "quotes": quotes,
    })


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def checkout(request):
    serializer = CheckoutSubmitSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    item_ids = data.pop("item_ids")
    quote_token = data.pop("quote_token", "")
    token = data.get("checkout_token")
    try:
        if token:
            payload = read_checkout_token(token, request.user)
            if payload["item_ids"] != item_ids:
                raise OrderError("Pilihan barang berubah. Hitung ulang checkout.")
            existing = Order.objects.filter(buyer=request.user, checkout_key=payload["key"]).first()
            if existing:
                return checkout_response(request, existing)
        elif data["delivery_method"] == Order.DeliveryMethod.PICKUP:
            # Preserve checkout from the original COD client.
            summary = selected_cart(request.user, item_ids)
            data["checkout_token"] = checkout_token(request.user, summary, item_ids=item_ids)
        else:
            raise OrderError("Hitung dan pilih ongkos kirim terlebih dahulu.")

        if data["delivery_method"] == Order.DeliveryMethod.COURIER:
            try:
                quote = signing.loads(quote_token, salt="order.mobile-rate", max_age=900)
            except signing.BadSignature as exc:
                raise OrderError("Tarif kurir tidak berlaku. Hitung dan pilih ongkir lagi.") from exc
            if quote["checkout"] != token:
                raise OrderError("Tarif kurir tidak sesuai. Hitung dan pilih ongkir lagi.")
            data["destination_postal_code"] = quote["postal_code"]
            data["shipping_quote"] = json.dumps(quote["rate"])

        data["payment_method"] = Order.PaymentMethod.COD
        order = create_order(request.user, data)
    except OrderError as error:
        raise ValidationError({"detail": str(error)}) from error

    return checkout_response(request, order)


def checkout_response(request, order):
    data = OrderDetailSerializer(order, context={"request": request}).data
    return Response(data, status=status.HTTP_201_CREATED)
