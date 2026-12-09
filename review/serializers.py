from rest_framework import serializers

from .models import Review
from product.models import Product


class ReviewSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="user.username", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)

    class Meta:
        model = Review
        fields = [
            "id",
            "product_id",
            "product_name",
            "username",
            "rating",
            "comment",
            "edited",
            "created_at",
        ]
        read_only_fields = fields


class ReviewWriteSerializer(serializers.ModelSerializer):
    product_id = serializers.PrimaryKeyRelatedField(
        source="product",
        queryset=Product.objects.all(),
        write_only=True,
        required=False,
    )

    class Meta:
        model = Review
        fields = ["product_id", "rating", "comment"]

    def validate_rating(self, value):
        if value < 1 or value > 5:
            raise serializers.ValidationError(
                "Rating harus antara 1 sampai 5."
            )
        return value

    def validate_comment(self, value):
        comment = value.strip()

        if not comment:
            raise serializers.ValidationError(
                "Komentar ulasan tidak boleh kosong."
            )

        if len(comment) > 500:
            raise serializers.ValidationError(
                "Komentar tidak boleh melebihi 500 karakter."
            )

        return comment

    def validate(self, attrs):
        if self.instance is None and "product" not in attrs:
            raise serializers.ValidationError({
                "product_id": "Produk wajib dipilih."
            })

        if self.instance is not None and "product" in attrs:
            raise serializers.ValidationError({
                "product_id": "Produk pada ulasan tidak dapat diubah."
            })

        return attrs