from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_http_methods, require_POST

from .forms import RegistrationForm, UserPreferencesForm
from .models import Favorite, UserPreferences
from apartments.models import Apartment


@require_http_methods(["GET", "POST"])
def register(request):
    if request.user.is_authenticated:
        return redirect("profile")

    form = RegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        return redirect("profile")

    return render(request, "accounts/register.html", {"form": form})


@login_required
def profile(request):
    preference = UserPreferences.objects.filter(user=request.user).first()
    if request.method == "POST":
        form = UserPreferencesForm(request.POST, instance=preference)
        if form.is_valid():
            preference = form.save(commit=False)
            preference.user = request.user
            preference.save()
            return redirect("profile")
    else:
        form = UserPreferencesForm(instance=preference)

    context = {
        "preference": preference,
        "form": form,
        "owned_apartments": Apartment.objects.filter(owner=request.user).prefetch_related("rooms"),
    }

    return render(request, "accounts/profile.html", context)


@login_required
def favorite_list(request):
    favorites = Favorite.objects.filter(user=request.user).select_related("apartment")
    return render(request, "accounts/favorite_list.html", {"favorites": favorites})


@login_required
@require_POST
def toggle_favorite(request, apartment_id):
    apartment = get_object_or_404(Apartment, pk=apartment_id)
    favorite, created = Favorite.objects.get_or_create(
        user=request.user,
        apartment=apartment,
    )
    if not created:
        favorite.delete()

    next_url = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        next_url = ""
    if next_url:
        return redirect(next_url)
    return redirect("apartment_detail", apartment_id=apartment.pk)
