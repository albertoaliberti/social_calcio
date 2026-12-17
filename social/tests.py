from datetime import date, timedelta

from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from teams.models import Assignment, CoachType, Position, Registration, Team
from teams.tests import make_user
from users.models import Club

from .models import Comment, CommentLike, Follow, Media, Post, PostLike, Visibility


class SocialTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.author = make_user("author")
        cls.reader = make_user("reader")
        cls.post = Post.objects.create(author=cls.author, text="Hello")
        cls.comment = Comment.objects.create(post=cls.post, author=cls.reader, text="Hi")

    def assertInvalid(self, obj):
        """Rejected both by validation (forms/admin) and by the database."""
        with self.assertRaises(ValidationError):
            obj.full_clean()
        with self.assertRaises(IntegrityError), transaction.atomic():
            obj.save()


class ConstraintTests(SocialTestCase):
    def test_follow_once(self):
        Follow.objects.create(follower=self.reader, followed=self.author)
        self.assertInvalid(Follow(follower=self.reader, followed=self.author))

    def test_cannot_follow_yourself(self):
        self.assertInvalid(Follow(follower=self.reader, followed=self.reader))

    def test_followers_and_following(self):
        Follow.objects.create(follower=self.reader, followed=self.author)
        self.assertEqual(self.author.followers.count(), 1)
        self.assertEqual(self.reader.following.count(), 1)

    def test_like_once(self):
        PostLike.objects.create(user=self.reader, post=self.post)
        self.assertInvalid(PostLike(user=self.reader, post=self.post))
        CommentLike.objects.create(user=self.author, comment=self.comment)
        self.assertInvalid(CommentLike(user=self.author, comment=self.comment))

    def test_media_of_a_post_or_a_comment(self):
        Media(file="photo.jpg", post=self.post).full_clean()
        Media(file="video.mp4", comment=self.comment).full_clean()
        self.assertInvalid(Media(file="photo.jpg"))
        self.assertInvalid(Media(file="photo.jpg", post=self.post, comment=self.comment))

    def test_media_extension(self):
        with self.assertRaises(ValidationError):
            Media(file="virus.exe", post=self.post).full_clean()


class VisibilityTests(SocialTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.followers_post = Post.objects.create(
            author=cls.author, text="For followers", visibility=Visibility.FOLLOWERS
        )
        cls.team_post = Post.objects.create(
            author=cls.author, text="For the team", visibility=Visibility.TEAM
        )
        club = Club.objects.create(user=make_user("club"), name="FC", vat_number="1")
        cls.team = Team.objects.create(name="U15", club=club)
        cls.today = timezone.localdate()
        Registration.objects.create(
            player=cls.author, team=cls.team, position=Position.FORWARD, start_date=date(2020, 1, 1)
        )

    def visible(self, user):
        return set(Post.objects.visible_to(user))

    def test_anonymous_sees_only_public(self):
        self.assertEqual(self.visible(AnonymousUser()), {self.post})

    def test_author_sees_everything(self):
        self.assertEqual(self.visible(self.author), {self.post, self.followers_post, self.team_post})

    def test_follower_sees_followers_posts(self):
        self.assertEqual(self.visible(self.reader), {self.post})
        Follow.objects.create(follower=self.reader, followed=self.author)
        self.assertEqual(self.visible(self.reader), {self.post, self.followers_post})

    def test_teammate_sees_team_posts(self):
        Assignment.objects.create(
            coach=self.reader, team=self.team, coach_type=CoachType.HEAD, start_date=date(2021, 1, 1)
        )
        self.assertEqual(self.visible(self.reader), {self.post, self.team_post})

    def test_former_teammate_does_not(self):
        Registration.objects.create(
            player=self.reader,
            team=self.team,
            position=Position.DEFENDER,
            start_date=date(2020, 1, 1),
            end_date=self.today - timedelta(days=1),
        )
        self.assertEqual(self.visible(self.reader), {self.post})

    def test_no_duplicates(self):
        """A teammate who is also a follower still gets each post once."""
        Follow.objects.create(follower=self.reader, followed=self.author)
        Assignment.objects.create(
            coach=self.reader, team=self.team, coach_type=CoachType.HEAD, start_date=date(2021, 1, 1)
        )
        posts = list(Post.objects.visible_to(self.reader))
        self.assertEqual(len(posts), len(set(posts)))
        self.assertEqual(set(posts), {self.post, self.followers_post, self.team_post})
