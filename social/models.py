"""
Social content: posts, comments, media, likes and follows.

From the ER diagrams:
- Post        -> POST (POST_PUBBLICATO_DA, POST_CORRELATO_A_PARTITA). The team of
                 a post is not stored: it comes from the author's periods.
- Comment     -> COMMENTO (AUTORE_COMMENTO, COMMENTO_AL_POST).
- Media       -> MEDIA, a file of exactly one post or one comment.
- PostLike, CommentLike -> LIKE_A_POST, LIKE_A_COMMENTO.
- Follow      -> who follows whom. No history: unfollowing deletes the row.
"""

from typing import ClassVar

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.validators import FileExtensionValidator
from django.db import models
from django.db.models import F, Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from matches.models import Match
from notifications.models import Notifiable
from teams.models import Team

MEDIA_EXTENSIONS = ["jpg", "jpeg", "png", "gif", "webp", "mp4", "mov", "webm"]


class Visibility(models.TextChoices):
    PUBLIC = "public", _("Public")
    FOLLOWERS = "followers", _("Followers")
    TEAM = "team", _("My teams")


class PostQuerySet(models.QuerySet):
    def visible_to(self, user):
        """Posts the user can see: public ones, their own, followers-only posts
        of people they follow, team-only posts of current teammates."""
        public = Q(visibility=Visibility.PUBLIC)
        if not user.is_authenticated:
            return self.filter(public)

        followed = get_user_model().objects.filter(followers__follower=user)
        today = timezone.localdate()
        teammates = Team.objects.of_user(user, today).members(today)

        return self.filter(
            public
            | Q(author=user)
            | Q(visibility=Visibility.FOLLOWERS, author__in=followed)
            | Q(visibility=Visibility.TEAM, author__in=teammates)
        )


class Post(Notifiable):
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, verbose_name=_("author")
    )
    text = models.TextField(_("text"), blank=True)
    visibility = models.CharField(
        _("visibility"), max_length=9, choices=Visibility.choices, default=Visibility.PUBLIC
    )
    match = models.ForeignKey(
        Match, on_delete=models.SET_NULL, null=True, blank=True, verbose_name=_("match")
    )
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    # typed as the queryset so the type checker sees its custom methods
    objects: ClassVar[PostQuerySet] = PostQuerySet.as_manager()  # pyright: ignore[reportAssignmentType, reportIncompatibleVariableOverride]

    class Meta(Notifiable.Meta):
        verbose_name = _("post")
        verbose_name_plural = _("posts")
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.author}: {self.text[:50]}"

    def notification_recipients(self):
        """The author's followers (for team-only posts: only current teammates)."""
        followers = get_user_model().objects.filter(
            following__followed__post=self, notify_posts=True
        )
        if self.visibility == Visibility.TEAM:
            today = timezone.localdate()
            followers = followers & Team.objects.of_user(self.author, today).members(today)
        return followers


class Comment(Notifiable):
    post = models.ForeignKey(Post, on_delete=models.CASCADE, verbose_name=_("post"))
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, verbose_name=_("author")
    )
    text = models.TextField(_("text"))
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    class Meta(Notifiable.Meta):
        verbose_name = _("comment")
        verbose_name_plural = _("comments")
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.author}: {self.text[:50]}"

    def notification_recipients(self):
        """The author of the post (unless commenting on their own post)."""
        return (
            get_user_model()
            .objects.filter(post__comment=self, notify_comments=True)
            .exclude(comment=self)
        )


class Media(models.Model):
    file = models.FileField(
        _("file"),
        upload_to="uploads/%Y/%m/",
        validators=[FileExtensionValidator(MEDIA_EXTENSIONS)],
    )
    post = models.ForeignKey(
        Post, on_delete=models.CASCADE, null=True, blank=True, verbose_name=_("post")
    )
    comment = models.ForeignKey(
        Comment, on_delete=models.CASCADE, null=True, blank=True, verbose_name=_("comment")
    )

    class Meta:
        verbose_name = _("media")
        verbose_name_plural = _("media")
        constraints = [
            models.CheckConstraint(
                condition=Q(post__isnull=False, comment__isnull=True)
                | Q(post__isnull=True, comment__isnull=False),
                name="media_post_or_comment",
                violation_error_message=_("A media belongs to either a post or a comment."),
            ),
        ]

    def __str__(self):
        return self.file.name


class PostLike(Notifiable):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, verbose_name=_("user")
    )
    post = models.ForeignKey(Post, on_delete=models.CASCADE, verbose_name=_("post"))
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    class Meta(Notifiable.Meta):
        verbose_name = _("post like")
        verbose_name_plural = _("post likes")
        constraints = [
            models.UniqueConstraint(
                fields=["user", "post"],
                name="postlike_unique_user_post",
                violation_error_message=_("This user already likes this post."),
            ),
        ]

    def __str__(self):
        return f"{self.user} - {self.post}"

    def notification_recipients(self):
        """The author of the post (unless liking their own post)."""
        return (
            get_user_model()
            .objects.filter(post__postlike=self, notify_post_likes=True)
            .exclude(postlike=self)
        )


class CommentLike(Notifiable):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, verbose_name=_("user")
    )
    comment = models.ForeignKey(Comment, on_delete=models.CASCADE, verbose_name=_("comment"))
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    class Meta(Notifiable.Meta):
        verbose_name = _("comment like")
        verbose_name_plural = _("comment likes")
        constraints = [
            models.UniqueConstraint(
                fields=["user", "comment"],
                name="commentlike_unique_user_comment",
                violation_error_message=_("This user already likes this comment."),
            ),
        ]

    def __str__(self):
        return f"{self.user} - {self.comment}"

    def notification_recipients(self):
        """The author of the comment (unless liking their own comment)."""
        return (
            get_user_model()
            .objects.filter(comment__commentlike=self, notify_comment_likes=True)
            .exclude(commentlike=self)
        )


class Follow(Notifiable):
    # user.following = who the user follows; user.followers = who follows the user
    follower = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="following",
        verbose_name=_("follower"),
    )
    followed = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="followers",
        verbose_name=_("followed"),
    )
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    class Meta(Notifiable.Meta):
        verbose_name = _("follow")
        verbose_name_plural = _("follows")
        constraints = [
            models.UniqueConstraint(
                fields=["follower", "followed"],
                name="follow_unique_pair",
                violation_error_message=_("This user already follows this user."),
            ),
            models.CheckConstraint(
                condition=~Q(follower=F("followed")),
                name="follow_not_self",
                violation_error_message=_("A user cannot follow themselves."),
            ),
        ]

    def __str__(self):
        return f"{self.follower} → {self.followed}"

    def notification_recipients(self):
        """The followed user."""
        return get_user_model().objects.filter(followers=self, notify_follows=True)
