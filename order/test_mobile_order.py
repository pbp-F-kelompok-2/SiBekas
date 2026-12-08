from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APITestCase

from cart.models import Cart
from product.models import Category, Product

from .models import Order


class MobileOrderTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        user = get_user_model().objects
        cls.buyer = user.create_user("buyer")
        cls.seller = user.create_user("seller")
        cls.other = user.create_user("other")
        cls.staff = user.create_user("staff", is_staff=True)
        category = Category.objects.create(name="Buku")
        cls.product = Product.objects.create(
            name="Kalkulus", category=category, price=45000, stock=4,
            weight_grams=600, seller=cls.seller,
        )
        cls.other_product = Product.objects.create(
            name="Aljabar", category=category, price=35000, stock=4,
            weight_grams=300, seller=cls.other,
        )
        cls.cart = Cart.objects.create(user=cls.buyer)
        cls.item = cls.cart.items.create(product=cls.product, quantity=2)
        cls.other_item = cls.cart.items.create(product=cls.other_product)

    def setUp(self):
        self.client.force_authenticate(self.buyer)
        self.preview = reverse("api:order-checkout-preview")
        self.checkout = reverse("api:order-checkout")
        self.contact = {
            "recipient_name": "Mahasiswa UI",
            "phone_number": "+62 812 3456 7890",
            "address": "Kantin Fasilkom UI",
        }

    def create_pickup(self, *item_ids):
        selection = {"item_ids": item_ids or [self.item.id]}
        preview = self.client.post(self.preview, selection, format="json")
        response = self.client.post(
            self.checkout,
            {**self.contact, **selection, "checkout_token": preview.data["checkout_token"]},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        return response.data["id"]

    def act(self, order_id, role, action, **fields):
        url = reverse("api:order-action", args=[order_id])
        return self.client.post(f"{url}?role={role}", {"action": action, **fields}, format="json")

    @patch("order.checkout_api.get_shipping_quotes")
    def test_courier_uses_signed_rate_and_selected_items_then_requires_resi(self, shipping):
        shipping.return_value = [{"courier": "J&T", "service": "EZ", "cost": 14000, "etd": "2 hari"}]
        selection = {"item_ids": [self.item.id], "delivery_method": "courier"}
        preview = self.client.post(
            self.preview, {**selection, "destination_postal_code": "16424"}, format="json"
        )
        self.assertEqual(preview.status_code, 200, preview.data)
        shipping.assert_called_once_with("16424", 1200, allow_estimates=False)
        self.assertEqual(preview.data["subtotal"], 90000)
        self.assertEqual(preview.data["items"], [
            {"name": "Kalkulus", "quantity": 2, "line_total": 90000}
        ])
        data = {
            **self.contact, **selection,
            "checkout_token": preview.data["checkout_token"],
            "quote_token": preview.data["quotes"][0]["token"],
            "shipping_cost": 1,
            "shipping_quote": '{"cost": 1}',
        }
        self.assertEqual(self.client.post(
            self.checkout, {**data, "quote_token": data["quote_token"] + "x"}, format="json"
        ).status_code, 400)
        another_preview = self.client.post(
            self.preview, {**selection, "destination_postal_code": "10110"}, format="json"
        )
        self.assertEqual(self.client.post(
            self.checkout, {**data, "checkout_token": another_preview.data["checkout_token"]}, format="json"
        ).status_code, 400)
        self.assertEqual(Order.objects.count(), 0)

        created = self.client.post(self.checkout, data, format="json")
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(created.data["total"], 104000)
        self.assertEqual(created.data["destination"], "16424")
        order_id = created.data["id"]
        self.assertEqual(self.client.post(self.checkout, data, format="json").data["id"], order_id)
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(list(self.cart.items.values_list("id", flat=True)), [self.other_item.id])
        self.assertEqual(self.act(order_id, "buyer", "complete").status_code, 400)
        self.client.force_authenticate(self.seller)
        self.assertEqual(self.act(order_id, "seller", "ship").status_code, 400)
        shipped = self.act(order_id, "seller", "ship", tracking_number="JNT123")
        self.assertEqual(shipped.status_code, 200, shipped.data)
        self.assertEqual(shipped.data["tracking_number"], "JNT123")
        self.assertEqual(self.act(order_id, "seller", "complete").status_code, 400)
        self.client.force_authenticate(self.buyer)
        completed = self.act(order_id, "buyer", "complete")
        self.assertEqual(completed.data["status"], "completed")
        self.assertEqual(completed.data["payment_status"], "paid")
        self.assertEqual(len(completed.data["events"]), 3)
        self.assertEqual(completed.data["allowed_actions"], [])

    @patch("order.checkout_api.get_shipping_quotes", return_value=[])
    def test_courier_provider_unavailable_leaves_cart_intact(self, shipping):
        response = self.client.post(
            self.preview,
            {"item_ids": [self.item.id], "delivery_method": "courier", "destination_postal_code": "16424"},
            format="json",
        )
        self.assertEqual(response.status_code, 503)
        self.assertFalse(Order.objects.exists())
        self.assertEqual(self.cart.items.count(), 2)

    def test_checkout_rejects_changed_price_and_foreign_item(self):
        selection = {"item_ids": [self.item.id]}
        preview = self.client.post(self.preview, selection, format="json")
        Product.objects.filter(pk=self.product.pk).update(price=46000)
        response = self.client.post(
            self.checkout,
            {**self.contact, **selection, "checkout_token": preview.data["checkout_token"]},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.post(self.preview, selection, format="json").status_code, 400)
        self.assertFalse(Order.objects.exists())
        self.assertEqual(self.cart.items.count(), 2)

    def test_staff_can_prepare_campus_orders_and_buyer_can_cancel_once(self):
        order_id = self.create_pickup()
        detail = reverse("api:order-detail", args=[order_id])
        queue = reverse("api:order-list")
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(f"{queue}?role=staff").status_code, 403)
        self.assertEqual(self.client.get(f"{detail}?role=seller").status_code, 404)
        self.assertEqual(self.act(order_id, "seller", "cancel").status_code, 404)
        self.client.force_authenticate(self.buyer)
        self.assertEqual(self.act(order_id, "buyer", "cancel").data["status"], "cancelled")
        self.assertEqual(self.act(order_id, "buyer", "cancel").status_code, 400)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 4)

        self.item = self.cart.items.create(product=self.product)
        order_id = self.create_pickup()
        self.client.force_authenticate(self.staff)
        self.assertEqual(self.client.get(f"{queue}?role=staff&status=active").data["count"], 1)
        self.assertEqual(self.act(order_id, "staff", "ship").data["status"], "shipped")
        self.client.force_authenticate(self.buyer)
        self.assertEqual(self.act(order_id, "buyer", "complete").data["status"], "completed")

    def test_seller_sees_own_items_and_dashboard_revenue(self):
        order_id = self.create_pickup(self.item.id, self.other_item.id)
        detail = reverse("api:order-detail", args=[order_id])
        self.client.force_authenticate(self.seller)
        invoice = self.client.get(f"{detail}?role=seller").data
        self.assertEqual([item["product_name"] for item in invoice["items"]], [self.product.name])
        self.assertEqual(invoice["seller_subtotal"], 90000)
        self.act(order_id, "seller", "ship")
        self.client.force_authenticate(self.buyer)
        self.act(order_id, "buyer", "complete")
        self.client.force_authenticate(self.seller)
        self.assertEqual(self.client.get(reverse("api:order-seller-dashboard")).data, {
            "active_listings": 1, "active_orders": 0, "completed_orders": 1, "revenue": 90000
        })
