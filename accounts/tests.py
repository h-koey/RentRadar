from django.test import TestCase
from django.contrib.auth import get_user_model
from django.urls import reverse

from apartments.models import Apartment
from .models import Favorite


class FavoriteTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="favorite-user",
            password="test-password",
        )
        self.apartment = Apartment.objects.create(
            name="Maple Apartments",
            street_address="123 Main Street",
            city="Champaign",
            zip_code="61820",
        )

    def test_authenticated_user_can_favorite_and_unfavorite_apartment(self):
        self.client.force_login(self.user)
        toggle_url = reverse("toggle_favorite", args=[self.apartment.pk])

        response = self.client.post(
            toggle_url,
            {"next": reverse("apartment_list")},
        )

        self.assertRedirects(response, reverse("apartment_list"))
        self.assertTrue(
            Favorite.objects.filter(
                user=self.user,
                apartment=self.apartment,
            ).exists()
        )
        self.assertContains(
            self.client.get(reverse("apartment_list")),
            "Saved",
        )
        self.assertContains(
            self.client.get(reverse("favorite_list")),
            self.apartment.name,
        )

        response = self.client.post(
            toggle_url,
            {"next": reverse("favorite_list")},
        )

        self.assertRedirects(response, reverse("favorite_list"))
        self.assertFalse(
            Favorite.objects.filter(
                user=self.user,
                apartment=self.apartment,
            ).exists()
        )

    def test_favorite_toggle_requires_login_and_post(self):
        toggle_url = reverse("toggle_favorite", args=[self.apartment.pk])

        response = self.client.post(toggle_url)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response["Location"],
            f"{reverse('login')}?next={toggle_url}",
        )
        self.client.force_login(self.user)
        response = self.client.get(toggle_url)
        self.assertEqual(response.status_code, 405)

    def test_favorite_list_requires_login(self):
        response = self.client.get(reverse("favorite_list"))

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response["Location"],
            f"{reverse('login')}?next={reverse('favorite_list')}",
        )
