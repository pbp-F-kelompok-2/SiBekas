from rest_framework import serializers

from product.serializers import ProductSerializer
from .models import CartItem


class CartItemSerializer(serializers.ModelSerializer):
    """Dipakai untuk menampilkan satu baris keranjang ke aplikasi mobile."""

    product = ProductSerializer(read_only=True)
    line_total = serializers.IntegerField(read_only=True)

    class Meta:
        model = CartItem
        fields = ["id", "product", "quantity", "line_total"]
        read_only_fields = fields


class CartItemAddSerializer(serializers.ModelSerializer):
    """Memeriksa input saat menambah barang: {"product": 3, "quantity": 1}."""

    class Meta:
        model = CartItem
        fields = ["product", "quantity"]
        extra_kwargs = {
            "product": {"required": True, "allow_null": False},
        }

    def validate_quantity(self, value):
        if value < 1:
            raise serializers.ValidationError("Jumlah minimal satu barang.")
        return value


class CartItemQuantitySerializer(serializers.ModelSerializer):
    """Memeriksa input saat mengubah jumlah: {"quantity": 2}."""

    class Meta:
        model = CartItem
        fields = ["quantity"]
        extra_kwargs = {
            "quantity": {"required": True},
        }

    def validate_quantity(self, value):
        product = self.instance.product

        if value < 1:
            raise serializers.ValidationError("Jumlah minimal satu barang.")
        if product is None:
            raise serializers.ValidationError("Produk sudah tidak tersedia.")
        if value > product.stock:
            raise serializers.ValidationError(
                f"Jumlah melebihi stok. Stok tersisa {product.stock}."
            )
        return value
