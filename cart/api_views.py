from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import Cart, CartItem
from .serializers import (
    CartItemAddSerializer,
    CartItemQuantitySerializer,
    CartItemSerializer,
)
from .services import cart_summary


def cart_data(user):
    """Menyusun isi keranjang milik user menjadi data yang siap dikirim sebagai JSON."""
    # cart_summary adalah aturan yang sama dengan halaman keranjang di website:
    # barang milik sendiri atau yang stoknya kurang tidak masuk subtotal.
    summary = cart_summary(user)

    status_by_id = {}
    for row in summary["available_items"] + summary["unavailable_items"]:
        status_by_id[row["id"]] = row

    items = []
    for cart_item in CartItem.objects.filter(cart__user=user).order_by("pk"):
        row = status_by_id[cart_item.pk]
        item = CartItemSerializer(cart_item).data
        item["available"] = row["available"]
        item["unavailable_reason"] = row["unavailable_reason"]
        items.append(item)

    return {
        "items": items,
        "subtotal": summary["subtotal"],
        "total_items": summary["total_items"],
    }


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def cart_detail(request):
    return Response(cart_data(request.user))


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def cart_item_add(request):
    serializer = CartItemAddSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    product = serializer.validated_data["product"]
    quantity = serializer.validated_data.get("quantity", 1)

    if product.seller == request.user:
        return Response(
            {"detail": "Kamu tidak dapat membeli produk milikmu sendiri."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    cart, created = Cart.objects.get_or_create(user=request.user)
    item = CartItem.objects.filter(cart=cart, product=product).first()

    # Kalau barangnya sudah ada di keranjang, jumlahnya ditambahkan.
    if item is None:
        new_quantity = quantity
    else:
        new_quantity = item.quantity + quantity

    if new_quantity > product.stock:
        return Response(
            {"detail": "Jumlah barang melebihi stok yang tersedia."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if item is None:
        CartItem.objects.create(cart=cart, product=product, quantity=new_quantity)
    else:
        item.quantity = new_quantity
        item.save()

    return Response(cart_data(request.user), status=status.HTTP_201_CREATED)


@api_view(["PATCH", "DELETE"])
@permission_classes([IsAuthenticated])
def cart_item_detail(request, item_id):
    # Filter cart__user membuat item di keranjang orang lain dianggap tidak ada (404).
    item = get_object_or_404(CartItem, pk=item_id, cart__user=request.user)

    if request.method == "DELETE":
        item.delete()
        return Response(cart_data(request.user))

    serializer = CartItemQuantitySerializer(item, data=request.data)
    serializer.is_valid(raise_exception=True)
    serializer.save()
    return Response(cart_data(request.user))
