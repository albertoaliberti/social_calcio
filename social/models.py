from users.models import User, TeamPlayerHistory
from datetime import timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4
from django.conf import settings
from django.db import models
from django.db.models import F, Q, OuterRef, Subquery
from django.utils import timezone
from matches.models import Match
from django.db.models.functions.datetime import TruncDate
from django.core.validators import FileExtensionValidator

from social.choices import PostVisibility


class MediaField(models.FileField):
    default_validators = [FileExtensionValidator(("png", "jpg", "mp4"))]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.upload_to = self.get_path

    @staticmethod
    def get_path(instance: models.Model, filename) -> str:
        extension = Path(filename).suffix.lower()
        return f"{instance._meta.model_name}/{uuid4()}{extension}"


class FollowerData(models.Model):
    follower = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="follower"
    )
    followed = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="followed"
    )

    class Meta:
        unique_together = ("followed", "follower")
        constraints = [
            models.CheckConstraint(
                condition=~Q(followed=F("follower")), name="cannot_follow_self"
            )
        ]


class Post(models.Model):
    media = MediaField()
    time = models.DateTimeField(auto_now_add=True)
    text = models.TextField()
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    _match = models.ForeignKey(Match, on_delete=models.SET_NULL, null=True, blank=True)
    visibility = models.CharField(choices=PostVisibility.choices)

    class Manager(models.QuerySet):
        def visible_by(self, user: User):
            return self.filter(
                Q(visibility=PostVisibility.everyone)
                | Q(
                    visibility=PostVisibility.team,
                    user__pk__in=Subquery(
                        TeamPlayerHistory.objects.filter(
                            team__in=Subquery(
                                TeamPlayerHistory.objects.filter(player=user)
                                .overlapping_date(  # type: ignore
                                    OuterRef(OuterRef("time__date")),
                                )
                                .values_list("team__pk", flat=True)
                            )
                        )
                        .overlapping_date(OuterRef("time__date"))  # type: ignore
                        .values_list("player__pk", flat=True)
                    ),
                )
                | Q(
                    visibility=PostVisibility.society,
                    user__pk__in=Subquery(
                        TeamPlayerHistory.objects.filter(
                            team__society__in=Subquery(
                                TeamPlayerHistory.objects.filter(player=user)
                                .overlapping_date(OuterRef(OuterRef("time__date")))  # type: ignore
                                .values_list("team__society", flat=True)
                            )
                        )
                        .overlapping_date(OuterRef("time__date"))  # type: ignore
                        .values_list("player__pk", flat=True)
                    ),
                )
                | Q(
                    # user follows post.user
                    visibility=PostVisibility.followers,
                    user__pk__in=user.follower.values_list("followed__pk", flat=True),  # type: ignore
                )
                | Q(user=user)
            )

    objects = Manager.as_manager()


class PostLike(models.Model):
    post = models.ForeignKey(Post, on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)

    class Meta:
        unique_together = ("post", "user")


class PostComment(models.Model):
    post = models.ForeignKey(Post, on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    time = models.DateTimeField(auto_now_add=True)
    comment = models.TextField()


class Story(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    media = MediaField()
    time = models.DateTimeField(auto_now_add=True)

    class Manager(models.QuerySet):
        def active(self):
            return self.filter(time__gte=timezone.localtime() - timedelta(hours=24))

    objects = Manager.as_manager()


class StoryView(models.Model):
    story = models.ForeignKey(Story, on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)

    class Meta:
        unique_together = ("story", "user")
