"""
Notifications (NOTIFICA in the ER diagrams), one row per recipient.

A notification points to the event that caused it with a generic foreign key.
Events are the models inheriting from Notifiable (PostLike, CommentLike,
Comment, Follow, Post, Match): each one says who must be notified about it,
and deleting the event (e.g. removing a like) deletes its notifications. The
kind of notification and who did the action are derived from the event, so
they are not stored.

Notifications are created by calling event.notify() explicitly right after
creating the event (not with signals, not from save()).
"""

from typing import ClassVar

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey, GenericRelation
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class NotificationQuerySet(models.QuerySet):
    def unread(self):
        return self.filter(read_at__isnull=True)

    def mark_read(self):
        """Mark the unread notifications as read; returns how many."""
        return self.unread().update(read_at=timezone.now())


class Notification(models.Model):
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, verbose_name=_("recipient")
    )
    content_type = models.ForeignKey(
        ContentType, on_delete=models.CASCADE, verbose_name=_("event type")
    )
    object_id = models.PositiveBigIntegerField(_("event id"))
    event = GenericForeignKey("content_type", "object_id")
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    read_at = models.DateTimeField(_("read at"), null=True, blank=True)

    # typed as the queryset so the type checker sees its custom methods
    objects: ClassVar[NotificationQuerySet] = NotificationQuerySet.as_manager()  # pyright: ignore[reportAssignmentType, reportIncompatibleVariableOverride]

    class Meta:
        verbose_name = _("notification")
        verbose_name_plural = _("notifications")
        ordering = ["-created_at"]
        indexes = [
            # used to find (and delete) the notifications of an event
            models.Index(fields=["content_type", "object_id"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["recipient", "content_type", "object_id"],
                name="notification_unique_recipient_event",
                violation_error_message=_("This user already has a notification for this event."),
            ),
        ]

    def __str__(self):
        return f"{self.recipient}: {self.event}"


class Notifiable(models.Model):
    """Abstract base of the events that can be notified.

    To add a kind of event: inherit from this class, implement
    notification_recipients(), add the matching preference to the User model
    and call event.notify() where the event is created.
    """

    notifications = GenericRelation(Notification)

    class Meta:
        abstract = True

    def notification_recipients(self):
        """Users to notify about this event: never the user who did the action,
        only those who enabled this kind of notification."""
        raise NotImplementedError

    def notify(self):
        """Create the notifications for this event (at most one per recipient).

        Called explicitly, e.g. by the view that creates a like. For now it runs
        in the same request; with many recipients it can move to a background
        task (django.tasks) without changing the callers.
        """
        content_type = ContentType.objects.get_for_model(self)
        Notification.objects.bulk_create(
            [
                Notification(recipient_id=user_id, content_type=content_type, object_id=self.pk)
                for user_id in self.notification_recipients().values_list("pk", flat=True)
            ],
            ignore_conflicts=True,
        )
