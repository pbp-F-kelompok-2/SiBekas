from rest_framework import serializers

from .forms import ProfileForm, RegisterForm
from .models import Profile


class ProfileSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="user.username", read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)
    is_staff = serializers.BooleanField(source="user.is_staff", read_only=True)
    total_orders = serializers.SerializerMethodField()
    total_listings = serializers.SerializerMethodField()
    total_reviews = serializers.SerializerMethodField()

    class Meta:
        model = Profile
        fields = ["username", "email", "is_staff", "full_name", "faculty", "student_id",
                  "phone_number", "address", "bio",
                  "total_orders", "total_listings", "total_reviews"]

    def get_total_orders(self, obj):
        return obj.user.orders.count()

    def get_total_listings(self, obj):
        return obj.user.products.count()

    def get_total_reviews(self, obj):
        return obj.user.reviews.count()

    def validate(self, attrs):
        # Reuse the existing website rules, including partial profile updates.
        fields = ProfileForm.Meta.fields
        values = {name: attrs.get(name, getattr(self.instance, name, "")) for name in fields}
        form = ProfileForm(values, instance=self.instance)
        if not form.is_valid():
            raise serializers.ValidationError(dict(form.errors))
        return {key: form.cleaned_data[key] for key in attrs}

class RegisterSerializer(serializers.Serializer):
    username = serializers.CharField()
    email = serializers.CharField()
    password1 = serializers.CharField(write_only=True)
    password2 = serializers.CharField(write_only=True)

    def validate(self, attrs):
        # Pakai ulang aturan website (domain UI, email unik, validasi password).
        form = RegisterForm(attrs)
        if not form.is_valid():
            raise serializers.ValidationError(dict(form.errors))
        self._form = form
        return attrs

    def create(self, validated_data):
        user = self._form.save()
        Profile.objects.get_or_create(user=user)
        return user