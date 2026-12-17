from datetime import date

from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from teams.models import Position, Registration, Team
from teams.tests import make_user

from .models import Club, User

REGISTRATION = {
    "username": "newbie",
    "email": "newbie@example.com",
    "password": "a-long-Secret-42",
    "first_name": "New",
    "last_name": "Bie",
    "birth_date": "2008-05-01",
    "gender": User.Gender.FEMALE,
}


class AuthApiTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = make_user("mario")  # password "pw"

    def login(self, password="pw"):
        return self.client.post(reverse("users:login"), {"username": "mario", "password": password})

    def use_token(self, token):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")

    # --- registration --------------------------------------------------------

    def test_register_creates_the_user(self):
        response = self.client.post(reverse("users:register"), REGISTRATION)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertNotIn("password", response.data)
        user = User.objects.get(username="newbie")
        self.assertTrue(user.check_password(REGISTRATION["password"]))

    def test_register_rejects_a_weak_password(self):
        response = self.client.post(reverse("users:register"), {**REGISTRATION, "password": "newbie"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("password", response.data)

    def test_register_rejects_a_used_email(self):
        response = self.client.post(reverse("users:register"), {**REGISTRATION, "email": self.user.email})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("email", response.data)

    # --- login / logout ------------------------------------------------------

    def test_login_returns_a_token_and_the_user(self):
        response = self.login()
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["user"]["username"], "mario")
        self.use_token(response.data["token"])
        self.assertEqual(self.client.get(reverse("users:me")).status_code, status.HTTP_200_OK)

    def test_login_with_a_wrong_password_fails(self):
        self.assertEqual(self.login("wrong").status_code, status.HTTP_400_BAD_REQUEST)

    def test_logout_closes_only_this_device(self):
        phone, browser = self.login().data["token"], self.login().data["token"]
        self.use_token(phone)
        self.assertEqual(self.client.post(reverse("users:logout")).status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(self.client.get(reverse("users:me")).status_code, status.HTTP_401_UNAUTHORIZED)
        self.use_token(browser)
        self.assertEqual(self.client.get(reverse("users:me")).status_code, status.HTTP_200_OK)

    def test_logoutall_closes_every_device(self):
        phone, browser = self.login().data["token"], self.login().data["token"]
        self.use_token(phone)
        self.client.post(reverse("users:logoutall"))
        self.use_token(browser)
        self.assertEqual(self.client.get(reverse("users:me")).status_code, status.HTTP_401_UNAUTHORIZED)

    # --- me ------------------------------------------------------------------

    def test_me_requires_login(self):
        self.assertEqual(self.client.get(reverse("users:me")).status_code, status.HTTP_401_UNAUTHORIZED)

    def test_me_shows_the_current_roles(self):
        club = Club.objects.create(user=make_user("club"), name="FC", vat_number="1")
        team = Team.objects.create(name="U15", club=club)
        Registration.objects.create(
            player=self.user, team=team, position=Position.FORWARD, start_date=date(2020, 1, 1)
        )
        self.client.force_authenticate(self.user)
        data = self.client.get(reverse("users:me")).data
        self.assertTrue(data["is_player"])
        self.assertFalse(data["is_coach"])
        self.assertEqual(len(data["roles"]), 1)

    def test_me_updates_profile_and_preferences_but_not_username(self):
        self.client.force_authenticate(self.user)
        response = self.client.patch(
            reverse("users:me"), {"height": 180, "notify_follows": False, "username": "luigi"}
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertEqual(self.user.height, 180)
        self.assertFalse(self.user.notify_follows)
        self.assertEqual(self.user.username, "mario")
