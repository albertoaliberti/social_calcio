from datetime import date, timedelta

from django.apps import apps
from django.test import TestCase
from django.utils import timezone

from matches.models import Match
from social.models import Comment, CommentLike, Follow, Post, PostLike, Visibility
from teams.models import Assignment, CoachType, Position, Registration, Team
from teams.tests import make_user
from users.models import Club

from .models import Notifiable, Notification


class NotificationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.author = make_user("author")
        cls.fan = make_user("fan")
        cls.teammate = make_user("teammate")
        cls.stranger = make_user("stranger")

        club = Club.objects.create(user=make_user("club"), name="FC", vat_number="1")
        cls.team = Team.objects.create(name="U15", club=club)
        cls.rival = Team.objects.create(name="Rival", club=club)
        Registration.objects.create(
            player=cls.author, team=cls.team, position=Position.FORWARD, start_date=date(2020, 1, 1)
        )
        Assignment.objects.create(
            coach=cls.teammate, team=cls.team, coach_type=CoachType.HEAD, start_date=date(2020, 1, 1)
        )
        Follow.objects.create(follower=cls.fan, followed=cls.author)
        Follow.objects.create(follower=cls.teammate, followed=cls.author)

        cls.post = Post.objects.create(author=cls.author, text="Hello")
        cls.comment = Comment.objects.create(post=cls.post, author=cls.fan, text="Hi")

    def recipients_of(self, event):
        event.notify()
        return {n.recipient for n in Notification.objects.filter(object_id=event.pk)
                if n.event == event}

    # --- who is notified -----------------------------------------------------

    def test_post_like_notifies_the_author(self):
        like = PostLike.objects.create(user=self.fan, post=self.post)
        self.assertEqual(self.recipients_of(like), {self.author})

    def test_liking_your_own_post_notifies_nobody(self):
        like = PostLike.objects.create(user=self.author, post=self.post)
        self.assertEqual(self.recipients_of(like), set())

    def test_comment_like_notifies_the_comment_author(self):
        like = CommentLike.objects.create(user=self.author, comment=self.comment)
        self.assertEqual(self.recipients_of(like), {self.fan})

    def test_comment_notifies_the_post_author(self):
        self.assertEqual(self.recipients_of(self.comment), {self.author})
        own = Comment.objects.create(post=self.post, author=self.author, text="Thanks")
        self.assertEqual(self.recipients_of(own), set())

    def test_follow_notifies_the_followed_user(self):
        follow = Follow.objects.create(follower=self.stranger, followed=self.author)
        self.assertEqual(self.recipients_of(follow), {self.author})

    def test_post_notifies_the_followers(self):
        self.assertEqual(self.recipients_of(self.post), {self.fan, self.teammate})

    def test_team_post_notifies_only_teammate_followers(self):
        post = Post.objects.create(author=self.author, text="Team", visibility=Visibility.TEAM)
        self.assertEqual(self.recipients_of(post), {self.teammate})

    def test_match_notifies_both_teams_on_the_match_day(self):
        rival_player = make_user("rival")
        Registration.objects.create(
            player=rival_player, team=self.rival, position=Position.DEFENDER, start_date=date(2020, 1, 1)
        )
        match = Match.objects.create(
            home_team=self.team, away_team=self.rival, kickoff=timezone.now() + timedelta(days=7)
        )
        self.assertEqual(
            self.recipients_of(match), {self.author, self.teammate, rival_player}
        )

    def test_notify_twice_does_not_duplicate(self):
        like = PostLike.objects.create(user=self.fan, post=self.post)
        like.notify()
        like.notify()
        self.assertEqual(Notification.objects.filter(recipient=self.author).count(), 1)

    # --- deleting the event deletes its notifications ------------------------

    def make_events(self):
        """One event of each kind, each with at least one recipient."""
        return [
            PostLike.objects.create(user=self.fan, post=self.post),
            CommentLike.objects.create(user=self.author, comment=self.comment),
            Comment.objects.create(post=self.post, author=self.fan, text="Again"),
            Follow.objects.create(follower=self.stranger, followed=self.author),
            Post.objects.create(author=self.author, text="Bye"),
            Match.objects.create(
                home_team=self.team, away_team=self.rival, kickoff=timezone.now() + timedelta(days=7)
            ),
        ]

    def test_every_event_model_is_covered(self):
        """A new Notifiable model must be added to make_events()."""
        notifiable = {m for m in apps.get_models() if issubclass(m, Notifiable)}
        self.assertEqual({type(event) for event in self.make_events()}, notifiable)

    def test_deleting_any_event_deletes_its_notifications(self):
        for event in self.make_events():
            with self.subTest(type(event).__name__):
                event.notify()
                self.assertTrue(event.notifications.exists())
                event.delete()
                self.assertFalse(
                    Notification.objects.filter(object_id=event.pk)
                    .filter(content_type__model=type(event)._meta.model_name)
                    .exists()
                )

    def test_deleting_a_post_deletes_the_notifications_of_its_likes(self):
        post = Post.objects.create(author=self.author, text="Bye")
        PostLike.objects.create(user=self.fan, post=post).notify()
        post.delete()
        self.assertFalse(Notification.objects.exists())

    # --- reading -------------------------------------------------------------

    def test_unread_and_mark_read(self):
        self.post.notify()
        notifications = Notification.objects.filter(recipient=self.fan)
        self.assertEqual(notifications.unread().count(), 1)
        self.assertEqual(notifications.mark_read(), 1)
        self.assertEqual(notifications.unread().count(), 0)

    # --- preferences ---------------------------------------------------------

    def test_preferences_are_respected(self):
        """(event, who would be notified, preference that turns it off)"""
        cases = [
            (PostLike.objects.create(user=self.fan, post=self.post), self.author, "notify_post_likes"),
            (CommentLike.objects.create(user=self.author, comment=self.comment), self.fan, "notify_comment_likes"),
            (self.comment, self.author, "notify_comments"),
            (Follow.objects.create(follower=self.stranger, followed=self.author), self.author, "notify_follows"),
            (self.post, self.fan, "notify_posts"),
            (
                Match.objects.create(
                    home_team=self.team, away_team=self.rival, kickoff=timezone.now() + timedelta(days=7)
                ),
                self.author,
                "notify_matches",
            ),
        ]
        for event, user, preference in cases:
            with self.subTest(preference):
                self.assertIn(user, event.notification_recipients())
                setattr(user, preference, False)
                user.save()
                self.assertNotIn(user, event.notification_recipients())
                setattr(user, preference, True)
                user.save()
