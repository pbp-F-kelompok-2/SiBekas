"""Checkout dari aplikasi mobile: barang terpilih di keranjang menjadi pesanan."""

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from cart.services import cart_summary

from .models import Order
from .serializers import OrderSerializer
from .services import OrderError, checkout_token, create_order


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def checkout(request):
    item_ids = request.data.get("item_ids", [])

    if not isinstance(item_ids, list) or len(item_ids) == 0:
        return Response(
            {"detail": "Pilih minimal satu barang untuk checkout."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    for item_id in item_ids:
        if not isinstance(item_id, int):
            return Response(
                {"detail": "item_ids harus berisi angka id item keranjang."},
                status=status.HTTP_400_BAD_REQUEST,
            )

    # Hanya item di keranjang milik user ini yang ikut terambil.
    summary = cart_summary(request.user, item_ids=item_ids)
    found_count = len(summary["available_items"]) + len(summary["unavailable_items"])

    if found_count != len(set(item_ids)) or summary["unavailable_items"]:
        return Response(
            {"detail": "Sebagian barang pilihan tidak tersedia. Periksa keranjang kembali."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    # Mobile hanya melayani ambil di kampus dengan bayar di tempat (COD).
    # Pilihan kurir dan ongkir tetap tersedia di website.
    data = {
        "recipient_name": request.data.get("recipient_name", ""),
        "phone_number": request.data.get("phone_number", ""),
        "address": request.data.get("address", ""),
        "notes": request.data.get("notes", ""),
        "delivery_method": Order.DeliveryMethod.PICKUP,
        "payment_method": Order.PaymentMethod.COD,
        "checkout_token": checkout_token(request.user, summary, item_ids=item_ids),
    }

    # create_order adalah fungsi yang sama dengan checkout di website:
    # memvalidasi data penerima, mengurangi stok, dan mengosongkan item dari keranjang.
    try:
        order = create_order(request.user, data)
    except OrderError as error:
        return Response({"detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)

    return Response(OrderSerializer(order).data, status=status.HTTP_201_CREATED)
