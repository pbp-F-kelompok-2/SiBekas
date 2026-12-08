from django.shortcuts import render, redirect
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth import views as auth_views
from django.urls import reverse_lazy
from .forms import RegisterForm, ProfileForm
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required
from .models import Profile, Favorite
from product.models import Product
from django.contrib import messages
from django.db.models.deletion import ProtectedError
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from django.shortcuts import get_object_or_404
from django.http import HttpResponse


def register(request):
    if request.method == "POST":
        form = RegisterForm(request.POST)

        if form.is_valid():
            user = form.save()
            Profile.objects.get_or_create(user=user)
            login(request, user)
            return redirect("profile:index")
    else:
        form = RegisterForm()

    return render(request, "profiles/register.html", {"form": form})


def login_view(request):
    if request.method == "POST":
        email = request.POST.get("email") # dari name="email"
        password = request.POST.get("password") # dari name = "password"

        user = User.objects.filter(email__iexact=email).first() #cari user based on email


        if user is not None:
            user = authenticate(
                request,
                username=user.username,
                password=password, #verif password usernya
            )

        if user is not None:
            login(request, user)
            next_url = request.POST.get("next") or request.GET.get("next", "")
            # menjaga keamanan
            if url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
                return redirect(next_url)
            return redirect("profile:index")

        return render(
            request,
            "profiles/login.html",
            {"error": "Email atau password salah."},
        )

    # GET
    return render(request, "profiles/login.html")

@login_required
@require_POST
def logout_view(request):
    logout(request)
    return redirect("profile:login")

@login_required
@require_POST
def edit_profile(request):
    profile, _ = Profile.objects.get_or_create(user=request.user)
    form = ProfileForm(request.POST, instance=profile)

    if form.is_valid():
        form.save()
        messages.success(request, "Profil berhasil diperbarui!")

        if request.headers.get("HX-Request"):
            response = render(
                request,
                "profiles/partials/profile_card.html",
                {
                    "profile": profile,
                    "total_orders": request.user.orders.count(),
                    "total_listings": Product.objects.filter(
                        seller=request.user
                    ).count(),
                    "total_reviews": request.user.reviews.count(),
                },
            )
            response["HX-Trigger"] = "profileUpdated"
            return response

        return redirect("profile:index")

    if request.headers.get("HX-Request"):
        return render(
            request,
            "profiles/partials/edit_profile_form.html",
            {"form": form},
            status=422,
        )

    messages.error(
        request,
        "Profil gagal diperbarui. Periksa kembali data yang kamu masukkan."
    )
    return render_profile(request, form=form)

class PasswordResetView(auth_views.PasswordResetView):
    template_name = "profiles/password_reset_form.html"
    email_template_name = "profiles/password_reset_email.html"
    subject_template_name = "profiles/password_reset_subject.txt"
    success_url = reverse_lazy("profile:password_reset_done")


class PasswordResetDoneView(auth_views.PasswordResetDoneView):
    template_name = "profiles/password_reset_done.html"


class PasswordResetConfirmView(auth_views.PasswordResetConfirmView):
    template_name = "profiles/password_reset_confirm.html"
    success_url = reverse_lazy("profile:password_reset_complete")


class PasswordResetCompleteView(auth_views.PasswordResetCompleteView):
    template_name = "profiles/password_reset_complete.html"

@login_required
def index(request):
    return render_profile(request)


def render_profile(request, *, form=None):
    profile, _ = Profile.objects.get_or_create(
        user=request.user
    )

    if form is None:
        form = ProfileForm(instance=profile)

    my_products = Product.objects.filter(
        seller=request.user
    ).select_related("category")

    favorites = Product.objects.filter(
        favorited_by__user=request.user
    ).select_related("category")

    return render(
        request,
        "profiles/index.html",
        {
            "profile": profile,
            "form": form,
            "my_products": my_products,
            "total_listings": my_products.count(),
            "total_orders": request.user.orders.count(),
            "total_reviews": request.user.reviews.count(),
            "favorites": favorites,
        },
    )

@login_required
@require_POST
def toggle_favorite(request, slug):
    product = get_object_or_404(Product, slug=slug)

    favorite, created = Favorite.objects.get_or_create(
        user=request.user,
        product=product,
    )

    if not created:
        favorite.delete()
        messages.success(request, "Produk dihapus dari favorit.")
    else:
        messages.success(request, "Produk ditambahkan ke favorit.")

    return redirect(product.get_absolute_url())

@login_required
@require_POST
def delete_account(request):
    user = request.user

    try:
        user.delete()
    except ProtectedError:
        messages.error(request, "Akun memiliki riwayat pesanan dan belum dapat dihapus. Riwayat transaksi tetap disimpan.")
        return redirect("profile:index")
    logout(request)

    messages.success(request, "Akun kamu berhasil dihapus.")

    return redirect("product:index")

