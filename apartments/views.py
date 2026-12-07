from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Prefetch
from django.http import HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import Favorite, UserPreferences
from .ai_ratings import RatingServiceError, rate_apartment_fit
from .forms import AdditionalRoomFormSet, ApartmentForm, RoomFormSet
from .models import Apartment, Room, RoomPriceHistory
from .services import add_apartment, add_room


def home(request):
    return render(request, "home.html")


def apartment_list(request):
    apartments = Apartment.objects.prefetch_related("rooms").all()
    favorite_apartment_ids = (
        set(
            Favorite.objects.filter(user=request.user).values_list(
                "apartment_id", flat=True
            )
        )
        if request.user.is_authenticated
        else set()
    )
    return render(
        request,
        "apartments/apartment_list.html",
        {
            "apartments": apartments,
            "favorite_apartment_ids": favorite_apartment_ids,
        },
    )


@login_required
def apartment_create(request):
    instance = Apartment()
    if request.method == "POST":
        apartment_form = ApartmentForm(request.POST, instance=instance)
        room_formset = RoomFormSet(request.POST, instance=instance)
        apartment_is_valid = apartment_form.is_valid()
        rooms_are_valid = room_formset.is_valid()
        if apartment_is_valid and rooms_are_valid:
            apartment_data = apartment_form.cleaned_data
            room_data = [
                {key: value for key, value in room.items() if key != "apartment"}
                for room in room_formset.cleaned_data
                if room
            ]
            with transaction.atomic():
                apartment = add_apartment(
                    **apartment_data,
                    owner=request.user,
                    first_room=room_data[0],
                )
                for room in room_data[1:]:
                    add_room(apartment, **room)
            messages.success(request, "Your apartment listing has been created.")
            return redirect("apartment_detail", apartment_id=apartment.pk)
    else:
        apartment_form = ApartmentForm(instance=instance)
        room_formset = RoomFormSet(instance=instance)

    return render(
        request,
        "apartments/apartment_form.html",
        {"form": apartment_form, "room_formset": room_formset},
    )


@login_required
def apartment_add_rooms(request, apartment_id):
    apartment = get_object_or_404(Apartment, pk=apartment_id)
    if apartment.owner_id != request.user.id:
        raise PermissionDenied

    if request.method == "POST":
        room_formset = AdditionalRoomFormSet(request.POST, prefix="rooms")
        if room_formset.is_valid():
            room_data = [
                form.cleaned_data
                for form in room_formset
                if form.cleaned_data
            ]
            with transaction.atomic():
                for room in room_data:
                    add_room(apartment, **room)
            messages.success(request, "Rooms added to your apartment listing.")
            return redirect("apartment_detail", apartment_id=apartment.pk)
    else:
        room_formset = AdditionalRoomFormSet(prefix="rooms")

    return render(
        request,
        "apartments/apartment_add_rooms.html",
        {"apartment": apartment, "room_formset": room_formset},
    )


@login_required
@require_POST
def apartment_delete(request, apartment_id):
    apartment = get_object_or_404(Apartment, pk=apartment_id)
    if apartment.owner_id != request.user.id:
        raise PermissionDenied

    apartment_name = apartment.name
    apartment.delete()
    messages.success(request, f"{apartment_name} and its rooms have been deleted.")
    return redirect("apartment_list")


def apartment_detail(request, apartment_id):
    apartment = get_object_or_404(Apartment, id=apartment_id)
    year_ago = timezone.localdate() - timedelta(days=365)
    recent_prices = RoomPriceHistory.objects.filter(
        effective_date__gte=year_ago,
        effective_date__lte=timezone.localdate(),
    ).order_by("effective_date")
    rooms = apartment.rooms.prefetch_related(
        Prefetch("price_history", queryset=recent_prices, to_attr="recent_price_history")
    )
    preferences = (
        UserPreferences.objects.filter(user=request.user).first()
        if request.user.is_authenticated
        else None
    )
    has_rating_preferences = bool(
        preferences
        and preferences.budget is not None
        and preferences.rent_control_preference
    )
    return render(
        request,
        "apartments/apartment_detail.html",
        {
            "apartment": apartment,
            "rooms": rooms,
            "lease_records": apartment.leaserecord_set.prefetch_related("apartmentcost_set"),
            "predictions": apartment.rentprediction_set.all(),
            "has_rating_preferences": has_rating_preferences,
            "is_owner": (
                request.user.is_authenticated
                and apartment.owner_id == request.user.id
            ),
            "is_favorite": (
                request.user.is_authenticated
                and Favorite.objects.filter(
                    user=request.user,
                    apartment=apartment,
                ).exists()
            ),
        },
    )


@login_required
@require_POST
def room_availability(request, room_id):
    room = get_object_or_404(Room.objects.select_related("apartment"), pk=room_id)
    if room.apartment.owner_id != request.user.id:
        raise PermissionDenied

    status = request.POST.get("status")
    if status not in {"available", "occupied"}:
        return HttpResponseBadRequest("Choose either available or occupied.")

    room.is_available = status == "available"
    room.save(update_fields=["is_available"])
    messages.success(request, f"Room {room.unit_number} marked {status}.")
    return redirect("apartment_detail", apartment_id=room.apartment_id)


@login_required
@require_POST
def apartment_rating(request, apartment_id):
    apartment = get_object_or_404(Apartment, pk=apartment_id)
    preferences = UserPreferences.objects.filter(user=request.user).first()
    if (
        not preferences
        or preferences.budget is None
        or not preferences.rent_control_preference
    ):
        return JsonResponse(
            {
                "error": "Add your budget and rent-control preference to your profile first.",
                "profile_url": "/profile/",
            },
            status=400,
        )

    user_context = request.POST.get("context", "").strip()
    if len(user_context) > 500:
        return JsonResponse({"error": "Additional context must be 500 characters or fewer."}, status=400)

    try:
        result = rate_apartment_fit(apartment, preferences, user_context)
    except RatingServiceError as exc:
        return JsonResponse(
            {
                "error": (
                    "Local AI ratings are unavailable. Ensure Ollama is running "
                    "and the configured model is installed."
                )
            },
            status=502,
        )

    return JsonResponse(result)


def apartment_list_api(request):
    if request.method != "GET":
        response = JsonResponse({"error": "Only GET is supported."}, status=405)
        response["Allow"] = "GET"
        return response

    today = timezone.localdate()
    year_ago = today - timedelta(days=365)
    recent_prices = RoomPriceHistory.objects.filter(
        effective_date__gte=year_ago,
        effective_date__lte=today,
    ).order_by("effective_date")
    apartments = Apartment.objects.prefetch_related(
        Prefetch("rooms__price_history", queryset=recent_prices, to_attr="recent_price_history")
    ).order_by("id")
    data = []
    for apartment in apartments:
        rooms = []
        for room in apartment.rooms.all():
            rooms.append(
                {
                    "id": room.id,
                    "unit_number": room.unit_number,
                    "bedroom_count": room.bedroom_count,
                    "bathroom_count": str(room.bathroom_count),
                    "square_footage": room.square_footage,
                    "current_monthly_rent": str(room.current_monthly_rent),
                    "max_occupancy": room.max_occupancy,
                    "current_occupants": room.current_occupants,
                    "is_available": room.is_available,
                    "price_history": [
                        {
                            "effective_date": price.effective_date.isoformat(),
                            "monthly_rent": str(price.monthly_rent),
                        }
                        for price in room.recent_price_history
                    ],
                }
            )
        data.append(
            {
                "id": apartment.id,
                "name": apartment.name,
                "average_rating": str(apartment.average_rating),
                "street_address": apartment.street_address,
                "city": apartment.city,
                "zip_code": apartment.zip_code,
                "rent_controlled": apartment.rent_controlled,
                "rooms": rooms,
            }
        )

    return JsonResponse({"apartments": data})
