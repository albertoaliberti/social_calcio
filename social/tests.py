from datetime import date, datetime, timedelta
from datetime import timezone as dt_timezone

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone

from matches.tests import MatchTestCase, at, create_match
from users.models import Society, Team, TeamPlayerHistory
from users.tests import create_user

from .choices import PostVisibility
from .models import FollowerData, Post, PostComment, PostLike, Story, StoryView

# Uploaded files stay in memory: the tests do not write on the disk
IN_MEMORY_STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
ALLOWED_MEDIA = ("photo.png", "photo.jpg", "video.mp4", "PHOTO.JPG")
REFUSED_MEDIA = ("page.html", "program.exe", "image.svg", "photo.jpg.exe", "no_extension")


def media(name="goal.jpg", content=b"content"):
    return SimpleUploadedFile(name, content)


@override_settings(STORAGES=IN_MEMORY_STORAGES)
class SocialTestCase(MatchTestCase):
    """Paolo publishes a post about Roma - Lazio, Anna is another user."""

    def setUp(self):
        super().setUp()
        self.paolo = create_user("paolo")
        self.anna = create_user("anna")
        self.post = self.create_post()

    def new_post(self, **fields):
        return Post(
            **{
                "media": media(),
                "text": "What a match!",
                "user": self.paolo,
                "_match": self.match,
                "visibility": PostVisibility.everyone,
                **fields,
            }
        )

    def create_post(self, **fields):
        post = self.new_post(**fields)
        post.full_clean()
        post.save()
        return post

    def assertInvalid(self, field, instance):
        """full_clean() reports an error on that field only."""
        with self.assertRaises(ValidationError) as error:
            instance.full_clean()
        self.assertEqual(list(error.exception.message_dict), [field])

    def assertCreatedNow(self, create):
        before = timezone.now()
        created = create()
        self.assertTrue(before <= created.time <= timezone.now())


class PostTests(SocialTestCase):
    # --- rejected ------------------------------------------------------------

    def test_user_is_required(self):
        self.assertInvalid("user", self.new_post(user=None))

    def test_text_is_required(self):
        self.assertInvalid("text", self.new_post(text=""))

    # --- accepted ------------------------------------------------------------

    def test_time_is_set_by_the_server(self):
        self.assertCreatedNow(self.create_post)

    def test_user_can_publish_many_posts(self):
        second = self.create_post()
        self.assertCountEqual(Post.objects.filter(user=self.paolo), [self.post, second])

    # --- deletion ------------------------------------------------------------

    def test_deleting_a_post_deletes_its_likes_and_comments(self):
        other_post = self.create_post()
        for post in (self.post, other_post):
            PostLike.objects.create(post=post, user=self.anna)
            PostComment.objects.create(post=post, user=self.anna, comment="Great!")

        self.post.delete()

        self.assertFalse(PostLike.objects.exclude(post=other_post).exists())
        self.assertFalse(PostComment.objects.exclude(post=other_post).exists())
        self.assertTrue(PostLike.objects.filter(post=other_post).exists())
        self.assertTrue(PostComment.objects.filter(post=other_post).exists())

    def test_deleting_a_user_deletes_only_their_posts(self):
        post_of_anna = self.create_post(user=self.anna)
        self.paolo.delete()
        self.assertEqual(list(Post.objects.all()), [post_of_anna])


class VisibilityTests:
    """The same rules for posts and stories: the classes below set `model` and create().

    Paolo, the author, plays for Roma. The team that counts is the one on the day of publication.
    """

    def setUp(self):
        super().setUp()
        other_society = Society.objects.create(name="Other club", vat_number="2")
        other_team = Team.objects.create(society=other_society, name="Other team")
        self.users = {"author": self.paolo, "without team": self.anna}
        for name in ("teammate", "same society", "follower", "followed", "former", "newcomer"):
            self.users[name] = create_user(name.replace(" ", "_"))

        beginning, transfer = date(2024, 1, 1), date(2025, 1, 1)
        self.register("author", self.roma, beginning)
        self.register("teammate", self.roma, beginning)
        self.register("same society", self.napoli, beginning)
        self.register("follower", other_team, beginning)
        self.register("followed", other_team, beginning)
        self.register("former", self.roma, beginning, transfer)
        self.register("former", other_team, transfer)
        self.register("newcomer", other_team, beginning, transfer)
        self.register("newcomer", self.roma, transfer)

        FollowerData.objects.create(follower=self.users["follower"], followed=self.paolo)
        FollowerData.objects.create(follower=self.paolo, followed=self.users["followed"])

    def register(self, name, team, start, end=None):
        TeamPlayerHistory.objects.create(
            player=self.users[name], team=team, start=start, end=end
        )

    def create_in(self, year, visibility):
        item = self.create(visibility=visibility)
        # auto_now_add ignores the time given to create(): only update() can change it
        self.model.objects.filter(pk=item.pk).update(
            time=datetime(year, 6, 1, 12, tzinfo=dt_timezone.utc)
        )
        return item

    def assertVisibleTo(self, item, *names):
        """Those users see it, all the others do not."""
        visible_to = [
            name
            for name, user in self.users.items()
            if self.model.objects.visible_by(user).filter(pk=item.pk).exists()
        ]
        self.assertCountEqual(visible_to, names)

    def test_everyone(self):
        self.assertVisibleTo(self.create_in(2026, PostVisibility.everyone), *self.users)

    def test_followers(self):
        """The users followed by the author do not see it: they have to follow him."""
        self.assertVisibleTo(
            self.create_in(2026, PostVisibility.followers), "author", "follower"
        )

    def test_team(self):
        self.assertVisibleTo(
            self.create_in(2026, PostVisibility.team), "author", "teammate", "newcomer"
        )

    def test_team_before_the_transfers(self):
        self.assertVisibleTo(
            self.create_in(2024, PostVisibility.team), "author", "teammate", "former"
        )

    def test_society(self):
        self.assertVisibleTo(
            self.create_in(2026, PostVisibility.society),
            "author", "teammate", "same society", "newcomer",
        )

    def test_society_before_the_transfers(self):
        self.assertVisibleTo(
            self.create_in(2024, PostVisibility.society),
            "author", "teammate", "same society", "former",
        )

    def test_author_without_team_sees_their_own_posts(self):
        for visibility in PostVisibility:
            with self.subTest(visibility):
                item = self.create(user=self.anna, visibility=visibility)
                self.assertIn(item, self.model.objects.visible_by(self.anna))

    def test_two_users_without_team_are_not_teammates(self):
        marco = create_user("marco")
        for visibility in (PostVisibility.team, PostVisibility.society):
            with self.subTest(visibility):
                item = self.create(user=marco, visibility=visibility)
                self.assertNotIn(item, self.model.objects.visible_by(self.anna))

    def test_it_is_not_repeated(self):
        """A teammate who is also a follower still sees it once."""
        FollowerData.objects.create(follower=self.users["teammate"], followed=self.paolo)
        item = self.create(visibility=PostVisibility.team)
        visible = self.model.objects.visible_by(self.users["teammate"])
        self.assertEqual(list(visible.filter(pk=item.pk)), [item])

    def test_it_makes_one_query(self):
        with self.assertNumQueries(1):
            list(self.model.objects.visible_by(self.users["teammate"]))

    def test_visibility_must_be_one_of_the_choices(self):
        for visibility in ("", "unknown"):
            with self.subTest(visibility), self.assertRaises(ValidationError) as error:
                self.create(visibility=visibility)
            self.assertEqual(list(error.exception.message_dict), ["visibility"])


class PostVisibilityTests(VisibilityTests, SocialTestCase):
    model = Post

    def create(self, **fields):
        return self.create_post(**fields)


class PostMediaTests(SocialTestCase):
    def test_media_is_required(self):
        self.assertInvalid("media", self.new_post(media=None))

    def test_other_file_types_are_rejected(self):
        for name in REFUSED_MEDIA:
            with self.subTest(name):
                self.assertInvalid("media", self.new_post(media=media(name)))

    def test_photos_and_videos_are_accepted(self):
        for name in ALLOWED_MEDIA:
            with self.subTest(name):
                self.new_post(media=media(name)).full_clean()

    def test_media_is_saved_with_its_content(self):
        post = self.create_post(media=media("video.mp4", b"a nice goal"))
        post.refresh_from_db()
        with post.media.open() as file:
            self.assertEqual(file.read(), b"a nice goal")

    def test_media_with_the_same_name_do_not_overwrite_each_other(self):
        first = self.create_post(media=media("same.jpg", b"first"))
        second = self.create_post(media=media("same.jpg", b"second"))
        for post, content in ((first, b"first"), (second, b"second")):
            post.refresh_from_db()
            with self.subTest(content), post.media.open() as file:
                self.assertEqual(file.read(), content)


class PostMatchTests(SocialTestCase):
    def setUp(self):
        super().setUp()
        self.other_match = create_match(
            at_home=self.milan, against=self.inter, start=at(15), end=at(17)
        )

    def test_match_is_optional(self):
        post = self.create_post(_match=None)
        post.refresh_from_db()
        self.assertIsNone(post._match)

    def test_deleting_a_match_keeps_its_posts(self):
        self.match.delete()
        self.post.refresh_from_db()
        self.assertIsNone(self.post._match)

    def test_match_can_have_posts_of_many_users(self):
        post_of_anna = self.create_post(user=self.anna)
        self.assertCountEqual(
            Post.objects.filter(_match=self.match), [self.post, post_of_anna]
        )

    def test_posts_of_a_match_do_not_include_the_ones_of_another(self):
        other_post = self.create_post(_match=self.other_match)
        self.assertEqual(list(Post.objects.filter(_match=self.match)), [self.post])
        self.assertEqual(list(Post.objects.filter(_match=self.other_match)), [other_post])


class PostLikeTests(SocialTestCase):
    model = PostLike

    # --- rejected ------------------------------------------------------------

    def test_user_cannot_like_a_post_twice(self):
        PostLike.objects.create(post=self.post, user=self.anna)
        self.assertRejected("violates unique constraint", post=self.post, user=self.anna)

    def test_full_clean_reports_the_second_like(self):
        """Forms and admin show an error instead of crashing."""
        PostLike.objects.create(post=self.post, user=self.anna)
        with self.assertRaises(ValidationError):
            PostLike(post=self.post, user=self.anna).full_clean()

    # --- accepted ------------------------------------------------------------

    def test_many_users_can_like_the_same_post(self):
        for user in (self.paolo, self.anna):
            PostLike.objects.create(post=self.post, user=user)
        self.assertEqual(PostLike.objects.filter(post=self.post).count(), 2)

    def test_user_can_like_many_posts(self):
        for post in (self.post, self.create_post()):
            PostLike.objects.create(post=post, user=self.anna)
        self.assertEqual(PostLike.objects.filter(user=self.anna).count(), 2)

    def test_user_can_like_again_after_removing_the_like(self):
        PostLike.objects.create(post=self.post, user=self.anna).delete()
        PostLike.objects.create(post=self.post, user=self.anna)
        self.assertEqual(PostLike.objects.filter(post=self.post).count(), 1)

    # --- deletion ------------------------------------------------------------

    def test_deleting_a_like_keeps_the_post(self):
        PostLike.objects.create(post=self.post, user=self.anna).delete()
        self.assertTrue(Post.objects.filter(pk=self.post.pk).exists())

    def test_deleting_a_user_deletes_only_their_likes(self):
        PostLike.objects.create(post=self.post, user=self.anna)
        like_of_paolo = PostLike.objects.create(post=self.post, user=self.paolo)
        self.anna.delete()
        self.assertEqual(list(PostLike.objects.all()), [like_of_paolo])


class PostCommentTests(SocialTestCase):
    # --- rejected ------------------------------------------------------------

    def test_comment_cannot_be_empty(self):
        self.assertInvalid(
            "comment", PostComment(post=self.post, user=self.anna, comment="")
        )

    # --- accepted ------------------------------------------------------------

    def test_time_is_set_by_the_server(self):
        self.assertCreatedNow(
            lambda: PostComment.objects.create(
                post=self.post, user=self.anna, comment="Great!"
            )
        )

    def test_user_can_comment_a_post_many_times(self):
        for text in ("Great!", "What a goal!"):
            PostComment.objects.create(post=self.post, user=self.anna, comment=text)
        self.assertCountEqual(
            PostComment.objects.filter(post=self.post).values_list("comment", flat=True),
            ["Great!", "What a goal!"],
        )

    def test_author_can_comment_their_own_post(self):
        PostComment.objects.create(post=self.post, user=self.paolo, comment="Thanks!")
        self.assertEqual(PostComment.objects.filter(post=self.post).count(), 1)

    def test_comment_is_not_a_like(self):
        PostComment.objects.create(post=self.post, user=self.anna, comment="Great!")
        self.assertEqual(PostLike.objects.filter(post=self.post).count(), 0)

    def test_user_can_like_and_comment_the_same_post(self):
        PostLike.objects.create(post=self.post, user=self.anna)
        PostComment.objects.create(post=self.post, user=self.anna, comment="Great!")
        self.assertEqual(PostLike.objects.filter(post=self.post).count(), 1)
        self.assertEqual(PostComment.objects.filter(post=self.post).count(), 1)

    # --- deletion ------------------------------------------------------------

    def test_deleting_a_comment_keeps_the_post_and_the_like(self):
        PostLike.objects.create(post=self.post, user=self.anna)
        PostComment.objects.create(post=self.post, user=self.anna, comment="Great!").delete()
        self.assertTrue(Post.objects.filter(pk=self.post.pk).exists())
        self.assertEqual(PostLike.objects.filter(post=self.post).count(), 1)

    def test_deleting_a_user_deletes_only_their_comments(self):
        PostComment.objects.create(post=self.post, user=self.anna, comment="Great!")
        comment_of_paolo = PostComment.objects.create(
            post=self.post, user=self.paolo, comment="Thanks!"
        )
        self.anna.delete()
        self.assertEqual(list(PostComment.objects.all()), [comment_of_paolo])


class FollowerDataTests(SocialTestCase):
    model = FollowerData

    # --- rejected ------------------------------------------------------------

    def test_user_cannot_follow_themselves(self):
        self.assertRejected("cannot_follow_self", followed=self.anna, follower=self.anna)

    def test_user_cannot_follow_someone_twice(self):
        FollowerData.objects.create(followed=self.paolo, follower=self.anna)
        self.assertRejected(
            "violates unique constraint", followed=self.paolo, follower=self.anna
        )

    # --- accepted ------------------------------------------------------------

    def test_two_users_can_follow_each_other(self):
        FollowerData.objects.create(followed=self.paolo, follower=self.anna)
        FollowerData.objects.create(followed=self.anna, follower=self.paolo)
        self.assertEqual(FollowerData.objects.count(), 2)

    # --- deletion ------------------------------------------------------------

    def test_deleting_a_user_deletes_both_directions(self):
        marco = create_user("marco")
        FollowerData.objects.create(followed=self.paolo, follower=self.anna)
        FollowerData.objects.create(followed=self.anna, follower=self.paolo)
        other = FollowerData.objects.create(followed=self.paolo, follower=marco)
        self.anna.delete()
        self.assertEqual(list(FollowerData.objects.all()), [other])


class StoryTestCase(SocialTestCase):
    """Paolo publishes a story, Anna can see it."""

    def setUp(self):
        super().setUp()
        self.story = self.create_story()

    def new_story(self, **fields):
        return Story(
            **{
                "user": self.paolo,
                "media": media(),
                "_match": self.match,
                "visibility": PostVisibility.everyone,
                **fields,
            }
        )

    def create_story(self, **fields):
        story = self.new_story(**fields)
        story.full_clean()
        story.save()
        return story


class StoryTests(StoryTestCase):
    # --- rejected ------------------------------------------------------------

    def test_user_is_required(self):
        self.assertInvalid("user", self.new_story(user=None))

    def test_media_is_required(self):
        self.assertInvalid("media", self.new_story(media=None))

    def test_other_file_types_are_rejected(self):
        for name in REFUSED_MEDIA:
            with self.subTest(name):
                self.assertInvalid("media", self.new_story(media=media(name)))

    # --- accepted ------------------------------------------------------------

    def test_photos_and_videos_are_accepted(self):
        for name in ALLOWED_MEDIA:
            with self.subTest(name):
                self.new_story(media=media(name)).full_clean()

    def test_media_is_saved_with_its_content(self):
        story = self.create_story(media=media("video.mp4", b"a nice goal"))
        story.refresh_from_db()
        with story.media.open() as file:
            self.assertEqual(file.read(), b"a nice goal")

    def test_time_is_set_by_the_server(self):
        self.assertCreatedNow(self.create_story)

    def test_match_is_optional(self):
        story = self.create_story(_match=None)
        story.refresh_from_db()
        self.assertIsNone(story._match)

    def test_user_can_publish_many_stories(self):
        second = self.create_story()
        self.assertCountEqual(Story.objects.filter(user=self.paolo), [self.story, second])

    # --- deletion ------------------------------------------------------------

    def test_deleting_a_match_keeps_its_stories(self):
        self.match.delete()
        self.story.refresh_from_db()
        self.assertIsNone(self.story._match)

    def test_deleting_a_story_deletes_only_its_views(self):
        other_story = self.create_story()
        StoryView.objects.create(story=self.story, user=self.anna)
        other_view = StoryView.objects.create(story=other_story, user=self.anna)
        self.story.delete()
        self.assertEqual(list(StoryView.objects.all()), [other_view])

    def test_deleting_a_user_deletes_only_their_stories(self):
        story_of_anna = self.create_story(user=self.anna)
        self.paolo.delete()
        self.assertEqual(list(Story.objects.all()), [story_of_anna])


class ActiveStoryTests(StoryTestCase):
    """A story can be seen for 24 hours."""

    def create_story_published(self, ago, **fields):
        story = self.create_story(**fields)
        # auto_now_add ignores the time given to create(): only update() can change it
        Story.objects.filter(pk=story.pk).update(time=timezone.now() - ago)
        return story

    def test_new_story_is_active(self):
        self.assertEqual(list(Story.objects.active()), [self.story])

    def test_story_is_active_until_24_hours(self):
        # one minute of margin: time goes on while the test runs
        almost_expired = self.create_story_published(timedelta(hours=23, minutes=59))
        self.assertCountEqual(Story.objects.active(), [self.story, almost_expired])

    def test_story_expires_after_24_hours(self):
        for ago in (timedelta(hours=24, minutes=1), timedelta(days=30)):
            with self.subTest(ago):
                self.create_story_published(ago)
                self.assertEqual(list(Story.objects.active()), [self.story])

    def test_expired_story_is_not_deleted(self):
        expired = self.create_story_published(timedelta(days=2))
        self.assertCountEqual(Story.objects.all(), [self.story, expired])

    def test_active_can_be_combined_with_other_filters(self):
        self.create_story_published(timedelta(days=2), user=self.anna)
        story_of_anna = self.create_story(user=self.anna)
        self.assertEqual(
            list(Story.objects.filter(user=self.anna).active()), [story_of_anna]
        )


class StoryVisibilityTests(VisibilityTests, StoryTestCase):
    model = Story

    def create(self, **fields):
        return self.create_story(**fields)

    def test_visible_by_and_active_can_be_combined(self):
        """Only the recent stories that the user can see, in whatever order they are called."""
        follower = self.users["follower"]
        visible = self.create(visibility=PostVisibility.followers)
        self.create(visibility=PostVisibility.team)
        expired = self.create(visibility=PostVisibility.followers)
        Story.objects.filter(pk=expired.pk).update(time=timezone.now() - timedelta(days=2))

        expected = [self.story, visible]
        self.assertCountEqual(Story.objects.visible_by(follower).active(), expected)
        self.assertCountEqual(Story.objects.active().visible_by(follower), expected)


class StoryViewTests(StoryTestCase):
    model = StoryView

    # --- rejected ------------------------------------------------------------

    def test_user_is_counted_once_per_story(self):
        StoryView.objects.create(story=self.story, user=self.anna)
        self.assertRejected("violates unique constraint", story=self.story, user=self.anna)

    def test_full_clean_reports_the_second_view(self):
        StoryView.objects.create(story=self.story, user=self.anna)
        with self.assertRaises(ValidationError):
            StoryView(story=self.story, user=self.anna).full_clean()

    # --- accepted ------------------------------------------------------------

    def test_many_users_can_view_the_same_story(self):
        for user in (self.anna, create_user("marco")):
            StoryView.objects.create(story=self.story, user=user)
        self.assertEqual(StoryView.objects.filter(story=self.story).count(), 2)

    def test_user_can_view_many_stories(self):
        for story in (self.story, self.create_story()):
            StoryView.objects.create(story=story, user=self.anna)
        self.assertEqual(StoryView.objects.filter(user=self.anna).count(), 2)

    # --- deletion ------------------------------------------------------------

    def test_deleting_a_view_keeps_the_story(self):
        StoryView.objects.create(story=self.story, user=self.anna).delete()
        self.assertTrue(Story.objects.filter(pk=self.story.pk).exists())

    def test_deleting_a_user_deletes_only_their_views(self):
        marco = create_user("marco")
        StoryView.objects.create(story=self.story, user=self.anna)
        view_of_marco = StoryView.objects.create(story=self.story, user=marco)
        self.anna.delete()
        self.assertEqual(list(StoryView.objects.all()), [view_of_marco])
