from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Apartment, Room, RoomPriceHistory


class ApartmentListingTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.owner = user_model.objects.create_user(
            username="owner",
            password="test-password",
        )
        self.other_user = user_model.objects.create_user(
            username="other",
            password="test-password",
        )

    def apartment_form_data(self):
        return {
            "name": "Maple Apartments",
            "street_address": "123 Main Street",
            "city": "Champaign",
            "zip_code": "61820",
            "rent_controlled": "on",
        }

    def room_form_data(self, **overrides):
        data = {
            "rooms-TOTAL_FORMS": "1",
            "rooms-INITIAL_FORMS": "0",
            "rooms-MIN_NUM_FORMS": "1",
            "rooms-MAX_NUM_FORMS": "1000",
            "rooms-0-unit_number": "101",
            "rooms-0-bedroom_count": "2",
            "rooms-0-bathroom_count": "1.5",
            "rooms-0-square_footage": "850",
            "rooms-0-current_monthly_rent": "1200.00",
            "rooms-0-max_occupancy": "2",
        }
        data.update(overrides)
        return data

    def test_owner_can_create_an_apartment_with_multiple_rooms(self):
        self.client.force_login(self.owner)
        data = self.apartment_form_data()
        data.update(self.room_form_data())
        data.update(
            {
                "rooms-TOTAL_FORMS": "2",
                "rooms-1-unit_number": "102",
                "rooms-1-bedroom_count": "1",
                "rooms-1-bathroom_count": "1.0",
                "rooms-1-square_footage": "600",
                "rooms-1-current_monthly_rent": "950.00",
                "rooms-1-max_occupancy": "1",
            }
        )

        response = self.client.post(reverse("apartment_create"), data)

        self.assertEqual(response.status_code, 302)
        apartment = Apartment.objects.get(name="Maple Apartments")
        self.assertEqual(apartment.owner, self.owner)
        self.assertEqual(apartment.rooms.count(), 2)
        self.assertEqual(RoomPriceHistory.objects.filter(room__apartment=apartment).count(), 2)

    def test_creation_requires_at_least_one_room(self):
        self.client.force_login(self.owner)
        data = self.apartment_form_data()
        data.update(
            {
                "rooms-TOTAL_FORMS": "1",
                "rooms-INITIAL_FORMS": "0",
                "rooms-MIN_NUM_FORMS": "1",
                "rooms-MAX_NUM_FORMS": "1000",
            }
        )

        response = self.client.post(reverse("apartment_create"), data)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Apartment.objects.count(), 0)
        self.assertContains(response, "Please submit at least 1 form")

    def test_listing_forms_start_with_one_room_form(self):
        self.client.force_login(self.owner)

        response = self.client.get(reverse("apartment_create"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["room_formset"].total_form_count(), 1)

    def test_only_apartment_owner_can_change_room_availability(self):
        apartment = Apartment.objects.create(
            owner=self.owner,
            name="Maple Apartments",
            street_address="123 Main Street",
            city="Champaign",
            zip_code="61820",
        )
        room = Room.objects.create(
            apartment=apartment,
            unit_number="101",
            bedroom_count=1,
            bathroom_count="1.0",
            square_footage=600,
            current_monthly_rent="950.00",
            max_occupancy=1,
        )
        url = reverse("room_availability", args=[room.pk])

        self.client.force_login(self.owner)
        response = self.client.post(url, {"status": "occupied"})
        self.assertEqual(response.status_code, 302)
        room.refresh_from_db()
        self.assertFalse(room.is_available)

        self.client.force_login(self.other_user)
        response = self.client.post(url, {"status": "available"})
        self.assertEqual(response.status_code, 403)
        room.refresh_from_db()
        self.assertFalse(room.is_available)

    def create_owned_apartment(self):
        return Apartment.objects.create(
            owner=self.owner,
            name="Maple Apartments",
            street_address="123 Main Street",
            city="Champaign",
            zip_code="61820",
        )

    def test_owner_can_add_rooms_to_existing_apartment(self):
        apartment = self.create_owned_apartment()
        self.client.force_login(self.owner)
        data = {
            "rooms-TOTAL_FORMS": "2",
            "rooms-INITIAL_FORMS": "0",
            "rooms-MIN_NUM_FORMS": "1",
            "rooms-MAX_NUM_FORMS": "1000",
            "rooms-0-unit_number": "101",
            "rooms-0-bedroom_count": "2",
            "rooms-0-bathroom_count": "1.5",
            "rooms-0-square_footage": "850",
            "rooms-0-current_monthly_rent": "1200.00",
            "rooms-0-max_occupancy": "2",
            "rooms-1-unit_number": "102",
            "rooms-1-bedroom_count": "1",
            "rooms-1-bathroom_count": "1.0",
            "rooms-1-square_footage": "600",
            "rooms-1-current_monthly_rent": "950.00",
            "rooms-1-max_occupancy": "1",
        }

        response = self.client.post(
            reverse("apartment_add_rooms", args=[apartment.pk]),
            data,
        )

        self.assertRedirects(
            response,
            reverse("apartment_detail", args=[apartment.pk]),
        )
        self.assertEqual(apartment.rooms.count(), 2)
        self.assertEqual(
            RoomPriceHistory.objects.filter(room__apartment=apartment).count(),
            2,
        )

    def test_add_rooms_form_starts_with_one_room_form(self):
        apartment = self.create_owned_apartment()
        self.client.force_login(self.owner)

        response = self.client.get(
            reverse("apartment_add_rooms", args=[apartment.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["room_formset"].total_form_count(), 1)

    def test_non_owner_cannot_add_rooms_or_delete_apartment(self):
        apartment = self.create_owned_apartment()
        self.client.force_login(self.other_user)

        add_response = self.client.get(
            reverse("apartment_add_rooms", args=[apartment.pk])
        )
        delete_response = self.client.post(
            reverse("apartment_delete", args=[apartment.pk])
        )

        self.assertEqual(add_response.status_code, 403)
        self.assertEqual(delete_response.status_code, 403)
        self.assertTrue(Apartment.objects.filter(pk=apartment.pk).exists())
        self.assertEqual(apartment.rooms.count(), 0)

    def test_owner_can_delete_apartment_and_related_rooms(self):
        apartment = self.create_owned_apartment()
        room = Room.objects.create(
            apartment=apartment,
            unit_number="101",
            bedroom_count=1,
            bathroom_count="1.0",
            square_footage=600,
            current_monthly_rent="950.00",
            max_occupancy=1,
        )
        self.client.force_login(self.owner)

        response = self.client.post(
            reverse("apartment_delete", args=[apartment.pk])
        )

        self.assertRedirects(response, reverse("apartment_list"))
        self.assertFalse(Apartment.objects.filter(pk=apartment.pk).exists())
        self.assertFalse(Room.objects.filter(pk=room.pk).exists())

    def test_profile_lists_owned_apartments(self):
        apartment = self.create_owned_apartment()
        self.client.force_login(self.owner)

        response = self.client.get(reverse("profile"))

        self.assertContains(response, "Owned apartments")
        self.assertContains(response, apartment.name)
        self.assertContains(
            response,
            reverse("apartment_detail", args=[apartment.pk]),
        )
