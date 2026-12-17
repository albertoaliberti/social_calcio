"""
Users of the social network.

There is a single generic User plus the Club account (1:1 with User).
Roles are not stored on the user: they are derived from the open periods in
the teams history (Registration -> player, Assignment -> coach,
Directorship -> executive), so a user can change role over time and the
history is kept. A user with no role is a GUEST (minimum permissions).
"""

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _


class User(AbstractUser):
    class Gender(models.TextChoices):
        MALE = "M", _("Male")
        FEMALE = "F", _("Female")
        OTHER = "O", _("Other")

    # Login with Django's standard username + password; email required and unique.
    email = models.EmailField(_("email address"), unique=True)

    # personal details
    first_name = models.CharField(_("first name"), max_length=150)
    last_name = models.CharField(_("last name"), max_length=150)
    birth_date = models.DateField(_("birth date"))
    gender = models.CharField(_("gender"), max_length=1, choices=Gender.choices)

    # body data (optional)
    weight = models.DecimalField(
        _("weight (kg)"), max_digits=4, decimal_places=1, null=True, blank=True
    )
    height = models.PositiveSmallIntegerField(_("height (cm)"), null=True, blank=True)

    # PARENT_AUTHORIZES: a minor has at most one authorizing parent,
    # a parent can authorize several minors.
    parent = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="children",
        verbose_name=_("parent"),
    )
    parent_authorization_date = models.DateField(
        _("parent authorization date"), null=True, blank=True
    )

    # notification preferences: one per kind of event (see notifications.Notifiable)
    notify_post_likes = models.BooleanField(_("likes on my posts"), default=True)
    notify_comment_likes = models.BooleanField(_("likes on my comments"), default=True)
    notify_comments = models.BooleanField(_("comments on my posts"), default=True)
    notify_follows = models.BooleanField(_("new followers"), default=True)
    notify_posts = models.BooleanField(_("posts of people I follow"), default=True)
    notify_matches = models.BooleanField(_("matches of my teams"), default=True)

    # for createsuperuser
    REQUIRED_FIELDS = ["email", "first_name", "last_name", "birth_date", "gender"]

    class Meta:
        verbose_name = _("user")
        verbose_name_plural = _("users")
        constraints = [
            # parent and authorization date are either both set or both empty
            models.CheckConstraint(
                condition=(
                    Q(parent__isnull=True, parent_authorization_date__isnull=True)
                    | Q(parent__isnull=False, parent_authorization_date__isnull=False)
                ),
                name="user_parent_authorization_complete",
            ),
        ]

    # --- roles (derived from the current periods) ------------------------------
    # The reverse relations (registration_set, children, ...) are added by Django
    # at startup, so the type checker cannot see them.

    @property
    def is_player(self):
        return self.registration_set.current().exists()  # pyright: ignore[reportAttributeAccessIssue]

    @property
    def is_coach(self):
        return self.assignment_set.current().exists()  # pyright: ignore[reportAttributeAccessIssue]

    @property
    def is_executive(self):
        return self.directorship_set.current().exists()  # pyright: ignore[reportAttributeAccessIssue]

    @property
    def is_parent(self):
        return self.children.exists()  # pyright: ignore[reportAttributeAccessIssue]

    @property
    def is_club(self):
        return Club.objects.filter(user=self).exists()

    @property
    def roles(self):
        """Translated names of the user's current roles; empty for a guest."""
        return [
            label
            for label, has_role in (
                (_("player"), self.is_player),
                (_("coach"), self.is_coach),
                (_("executive"), self.is_executive),
                (_("parent"), self.is_parent),
                (_("club"), self.is_club),
            )
            if has_role
        ]

    @property
    def is_guest(self):
        """No current role: minimum permissions."""
        return not self.roles


class Club(models.Model):
    """Club account: a user that represents a football club (SOCIETA)."""

    user = models.OneToOneField(
        User, on_delete=models.CASCADE, primary_key=True, verbose_name=_("user")
    )
    name = models.CharField(_("club name"), max_length=200)
    vat_number = models.CharField(_("VAT number"), max_length=11, unique=True)

    class Meta:
        verbose_name = _("club")
        verbose_name_plural = _("clubs")

    def __str__(self):
        return self.name
