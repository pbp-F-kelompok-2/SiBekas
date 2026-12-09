"""Checkpoint 1: live read endpoints for every module, plus mobile authentication."""

from django.urls import path
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from cart import api_views as cart_api
from order.api_views import MyOrderActionAPI, MyOrderDetailAPI, MyOrderListAPI, SellerDashboardAPI
from order.checkout_api import checkout, checkout_preview
from product.api_views import CategoryListAPI, ProductDetailAPI, ProductListAPI
from profiles.api_views import FavoriteListAPI, LoginAPI, LogoutAPI, MyProfileAPI, RegisterAPIView, FavoriteAPIView, DeleteAccountAPIView
from review.api_views import (
    EligibleReviewListAPI,
    ReviewCreateAPI,
    ReviewDetailAPI,
    ReviewListAPI,
    ReviewSummaryAPI,
)

app_name = "api"


@api_view(["GET"])
@permission_classes([AllowAny])
def api_root(request):
    return Response({"name": "SiBekas API", "version": "v1", "checkpoint": 1,
                     "modules": ["products/", "profile/", "cart/", "orders/", "reviews/"]})


urlpatterns = [
    path("", api_root, name="root"),
    path("auth/login/", LoginAPI.as_view(), name="login"),
    path("auth/register/", RegisterAPIView.as_view(), name="api-register"),
    path("auth/logout/", LogoutAPI.as_view(), name="logout"),
    path("products/", ProductListAPI.as_view(), name="product-list"),
    path("products/<int:pk>/", ProductDetailAPI.as_view(), name="product-detail"),
    path("categories/", CategoryListAPI.as_view(), name="category-list"),
    path("profile/", MyProfileAPI.as_view(), name="profile"),
    path("profile/favorites/", FavoriteListAPI.as_view(), name="favorites"),
    path("profile/favorites/<int:product_id>/", FavoriteAPIView.as_view(), name="api-favorite"),
    path("profile/account/", DeleteAccountAPIView.as_view(), name="api-delete-account"),
    path("cart/", cart_api.cart_detail, name="cart"),
    path("cart/items/", cart_api.cart_item_add, name="cart-item-add"),
    path("cart/items/<int:item_id>/", cart_api.cart_item_detail, name="cart-item-detail"),
    path("orders/", MyOrderListAPI.as_view(), name="order-list"),
    path("orders/checkout/", checkout, name="order-checkout"),
    path("orders/checkout/preview/", checkout_preview, name="order-checkout-preview"),
    path("orders/seller-dashboard/", SellerDashboardAPI.as_view(), name="order-seller-dashboard"),
    path("orders/<uuid:pk>/", MyOrderDetailAPI.as_view(), name="order-detail"),
    path("orders/<uuid:pk>/actions/", MyOrderActionAPI.as_view(), name="order-action"),
    path("reviews/", ReviewListAPI.as_view(), name="review-list"),
    path("reviews/eligible/", EligibleReviewListAPI.as_view(), name="review-eligible"),
    path("reviews/create/", ReviewCreateAPI.as_view(), name="review-create"),
    path("reviews/<int:pk>/", ReviewDetailAPI.as_view(), name="review-detail"),
    path("reviews/summary/", ReviewSummaryAPI.as_view(), name="review-summary"),
]
