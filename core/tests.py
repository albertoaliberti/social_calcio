from datetime import date
from io import StringIO

from django.core.management import call_command
from django.test import SimpleTestCase
from rest_framework import generics, serializers, status
from rest_framework.test import APIRequestFactory, APITestCase, force_authenticate

from notifications.models import Notification
from social.models import Follow, Post, PostLike
from teams.models import Position, Registration, Team
from teams.tests import make_user
from users.models import Club

from .api import ModelValidationMixin, NotifyOnCreateMixin


# Test-only serializers and views: the real endpoints will follow the same pattern.

class PostLikeSerializer(ModelValidationMixin, serializers.ModelSerializer):
    user = serializers.HiddenField(default=serializers.CurrentUserDefault())

    class Meta:
        model = PostLike
        fields = ["id", "user", "post"]


class FollowSerializer(ModelValidationMixin, serializers.ModelSerializer):
    follower = serializers.HiddenField(default=serializers.CurrentUserDefault())

    class Meta:
        model = Follow
        fields = ["id", "follower", "followed"]


class RegistrationSerializer(ModelValidationMixin, serializers.ModelSerializer):
    class Meta:
        model = Registration
        fields = ["id", "player", "team", "position", "start_date", "end_date"]


class PostLikeCreate(NotifyOnCreateMixin, generics.CreateAPIView):
    serializer_class = PostLikeSerializer


class FollowCreate(NotifyOnCreateMixin, generics.CreateAPIView):
    serializer_class = FollowSerializer


class RegistrationCreate(generics.CreateAPIView):
    serializer_class = RegistrationSerializer


class ApiMixinTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.author = make_user("author")
        cls.fan = make_user("fan")
        cls.post = Post.objects.create(author=cls.author, text="Hello")
        club = Club.objects.create(user=make_user("club"), name="FC", vat_number="1")
        cls.team = Team.objects.create(name="U15", club=club)

    def post_as(self, user, view, data):
        request = APIRequestFactory().post("/", data, format="json")
        force_authenticate(request, user=user)
        with self.captureOnCommitCallbacks(execute=True):
            return view.as_view()(request)

    # --- notifications -------------------------------------------------------

    def test_creating_an_event_notifies_the_recipients(self):
        response = self.post_as(self.fan, PostLikeCreate, {"post": self.post.pk})
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        like = PostLike.objects.get(pk=response.data["id"])
        self.assertEqual(like.user, self.fan)
        self.assertEqual([n.recipient for n in like.notifications.all()], [self.author])

    def test_follow_notifies_the_followed_user(self):
        response = self.post_as(self.fan, FollowCreate, {"followed": self.author.pk})
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(Notification.objects.filter(recipient=self.author).exists())

    def test_rejected_event_notifies_nobody(self):
        response = self.post_as(self.fan, FollowCreate, {"followed": self.fan.pk})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Notification.objects.exists())

    # --- model validation ----------------------------------------------------

    def test_duplicate_like_is_a_bad_request(self):
        self.post_as(self.fan, PostLikeCreate, {"post": self.post.pk})
        response = self.post_as(self.fan, PostLikeCreate, {"post": self.post.pk})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(PostLike.objects.count(), 1)

    def registration(self, start, end=None):
        return self.post_as(self.author, RegistrationCreate, {
            "player": self.fan.pk, "team": self.team.pk, "position": Position.FORWARD,
            "start_date": start, "end_date": end,
        })

    def test_overlapping_registration_is_a_bad_request(self):
        self.assertEqual(self.registration("2024-01-01").status_code, status.HTTP_201_CREATED)
        response = self.registration("2024-06-01", "2024-12-31")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("non_field_errors", response.data)

    def test_clean_errors_are_reported_on_the_field(self):
        response = self.registration("2024-06-01", "2024-01-01")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("end_date", response.data)
        self.assertFalse(Registration.objects.filter(start_date=date(2024, 6, 1)).exists())


class OpenApiSchemaTests(SimpleTestCase):
    def test_schema_is_valid_and_complete(self):
        """The Flutter client is generated from the schema: no warnings allowed."""
        call_command("spectacular", "--validate", "--fail-on-warn", stdout=StringIO())
