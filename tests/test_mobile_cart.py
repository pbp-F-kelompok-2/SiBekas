"""Tes endpoint keranjang dan checkout untuk aplikasi mobile."""

from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework.test import APITestCase

from cart.models import Cart, CartItem
from order.models import Order
from product.models import Category, Product


class MobileCartTest(APITestCase):
    def setUp(self):
        self.buyer = User.objects.create_user("cart_buyer", password="test-cart-password")
        self.seller = User.objects.create_user("cart_seller", password="test-cart-password")
        self.other = User.objects.create_user("cart_other", password="test-cart-password")
        self.category = Category.objects.create(name="Buku")
        self.product = Product.objects.create(
            name="Buku Kalkulus",
            description="Buku kuliah layak pakai",
            price=45000,
            stock=3,
            seller=self.seller,
            category=self.category,
        )
        self.add_url = reverse("api:cart-item-add")
        self.client.force_authenticate(self.buyer)

    def add_product(self, quantity=1):
        return self.client.post(
            self.add_url,
            {"product": self.product.pk, "quantity": quantity},
            format="json",
        )

    def test_add_requires_login(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.add_product().status_code, 401)

    def test_add_creates_item_and_returns_cart(self):
        response = self.add_product(2)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(len(response.data["items"]), 1)
        self.assertEqual(response.data["items"][0]["quantity"], 2)
        self.assertEqual(response.data["subtotal"], 90000)
        self.assertEqual(response.data["total_items"], 2)

    def test_add_same_product_increases_quantity(self):
        self.add_product(1)
        response = self.add_product(1)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(CartItem.objects.filter(cart__user=self.buyer).count(), 1)
        self.assertEqual(response.data["items"][0]["quantity"], 2)

    def test_add_rejects_quantity_above_stock(self):
        self.assertEqual(self.add_product(4).status_code, 400)
        self.add_product(3)
        self.assertEqual(self.add_product(1).status_code, 400)

    def test_add_rejects_invalid_input(self):
        self.assertEqual(self.add_product(0).status_code, 400)
        response = self.client.post(self.add_url, {"quantity": 1}, format="json")
        self.assertEqual(response.status_code, 400)
        response = self.client.post(self.add_url, {"product": 999999}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_add_rejects_own_product(self):
        self.client.force_authenticate(self.seller)
        self.assertEqual(self.add_product().status_code, 400)
        self.assertFalse(CartItem.objects.filter(cart__user=self.seller).exists())

    def test_update_quantity(self):
        item_id = self.add_product(1).data["items"][0]["id"]
        url = reverse("api:cart-item-detail", args=[item_id])

        response = self.client.patch(url, {"quantity": 3}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["items"][0]["quantity"], 3)
        self.assertEqual(response.data["subtotal"], 135000)

        self.assertEqual(self.client.patch(url, {"quantity": 4}, format="json").status_code, 400)
        self.assertEqual(self.client.patch(url, {"quantity": 0}, format="json").status_code, 400)
        self.assertEqual(self.client.patch(url, {}, format="json").status_code, 400)
        self.assertEqual(CartItem.objects.get(pk=item_id).quantity, 3)

    def test_delete_item(self):
        item_id = self.add_product(1).data["items"][0]["id"]
        url = reverse("api:cart-item-detail", args=[item_id])

        response = self.client.delete(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["items"], [])
        self.assertEqual(self.client.delete(url).status_code, 404)

    def test_cannot_change_other_users_item(self):
        other_cart = Cart.objects.create(user=self.other)
        other_item = CartItem.objects.create(cart=other_cart, product=self.product, quantity=1)
        url = reverse("api:cart-item-detail", args=[other_item.pk])

        self.assertEqual(self.client.patch(url, {"quantity": 2}, format="json").status_code, 404)
        self.assertEqual(self.client.delete(url).status_code, 404)
        self.assertEqual(CartItem.objects.get(pk=other_item.pk).quantity, 1)


class MobileCheckoutTest(APITestCase):
    def setUp(self):
        self.buyer = User.objects.create_user("checkout_buyer", password="test-cart-password")
        self.seller = User.objects.create_user("checkout_seller", password="test-cart-password")
        self.category = Category.objects.create(name="Elektronik")
        self.product = Product.objects.create(
            name="Kalkulator",
            description="Kalkulator ilmiah",
            price=80000,
            stock=2,
            seller=self.seller,
            category=self.category,
        )
        self.other_product = Product.objects.create(
            name="Lampu Belajar",
            description="Lampu meja",
            price=50000,
            stock=1,
            seller=self.seller,
            category=self.category,
        )
        self.cart = Cart.objects.create(user=self.buyer)
        self.item = CartItem.objects.create(cart=self.cart, product=self.product, quantity=2)
        self.other_item = CartItem.objects.create(cart=self.cart, product=self.other_product, quantity=1)
        self.url = reverse("api:order-checkout")
        self.client.force_authenticate(self.buyer)

    def checkout_data(self, item_ids):
        return {
            "item_ids": item_ids,
            "recipient_name": "Mahasiswa UI",
            "phone_number": "081234567890",
            "address": "Kantin Fasilkom UI",
            "notes": "",
        }

    def test_checkout_requires_login(self):
        self.client.force_authenticate(None)
        response = self.client.post(self.url, self.checkout_data([self.item.pk]), format="json")
        self.assertEqual(response.status_code, 401)

    def test_checkout_selected_item_creates_order(self):
        response = self.client.post(self.url, self.checkout_data([self.item.pk]), format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["total"], 160000)
        self.assertEqual(response.data["delivery_method"], "pickup")

        # Pesanan tersimpan, stok berkurang, dan hanya item terpilih yang keluar dari keranjang.
        self.assertEqual(Order.objects.filter(buyer=self.buyer).count(), 1)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 0)
        self.assertFalse(CartItem.objects.filter(pk=self.item.pk).exists())
        self.assertTrue(CartItem.objects.filter(pk=self.other_item.pk).exists())

    def test_checkout_rejects_empty_or_invalid_selection(self):
        for item_ids in [[], "1", ["abc"], [999999]]:
            response = self.client.post(self.url, self.checkout_data(item_ids), format="json")
            self.assertEqual(response.status_code, 400)
        self.assertFalse(Order.objects.exists())

    def test_checkout_rejects_item_above_stock(self):
        self.product.stock = 1
        self.product.save()
        response = self.client.post(self.url, self.checkout_data([self.item.pk]), format="json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Order.objects.exists())

    def test_checkout_rejects_invalid_recipient_data(self):
        data = self.checkout_data([self.item.pk])
        data["phone_number"] = "bukan nomor"
        response = self.client.post(self.url, data, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Order.objects.exists())
        self.assertTrue(CartItem.objects.filter(pk=self.item.pk).exists())
