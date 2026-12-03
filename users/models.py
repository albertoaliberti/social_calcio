"""
Users of the social network.

User generalization (partial, overlapping) from the ER diagrams:
- User -> base user. With no linked profile it is a GUEST (minimum permissions).
- Player, Coach, Parent, Executive, Club -> specific profiles, 1:1 with User.

A user can have several profiles at once (e.g. player and coach), so the
"type" is not a field: it is derived from which profiles exist.
Generic tables (posts, comments, likes, follows, notifications) point to
settings.AUTH_USER_MODEL; specific ones (registrations, appointments, stats)
point to the profile.
"""

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _


class User(AbstractUser):
    """Base user. On its own it represents a GUEST."""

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

    # for CLI
    REQUIRED_FIELDS = ["email", "first_name", "last_name", "birth_date", "gender"]

    class Meta:
        verbose_name = _("user")
        verbose_name_plural = _("users")

    # --- roles ---------------------------------------------------------------
    # Roles are derived from the model metadata (the reverse one-to-one
    # relations to the Profile subclasses), so adding a new profile model
    # automatically makes it a role: no hardcoded names to keep in sync.

    @classmethod
    def profile_relations(cls):
        """Reverse one-to-one relations from User to every Profile subclass."""
        return [
            rel
            for rel in cls._meta.related_objects
            if rel.one_to_one and issubclass(rel.related_model, Profile)
        ]

    def get_profile(self, profile_model):
        """The user's profile of the given model, or None if missing."""
        for rel in self.profile_relations():
            if rel.related_model is profile_model:
                # RelatedObjectDoesNotExist is an AttributeError -> default None
                return getattr(self, rel.get_accessor_name(), None)
        raise ValueError(f"{profile_model!r} is not a Profile model")

    def has_profile(self, profile_model):
        return self.get_profile(profile_model) is not None

    @property
    def profiles(self):
        """All the user's profile instances; empty for a guest."""
        return [
            profile
            for rel in self.profile_relations()
            if (profile := getattr(self, rel.get_accessor_name(), None)) is not None
        ]

    @property
    def roles(self):
        """Profile models (classes) the user has, e.g. [Player, Coach]."""
        return [type(profile) for profile in self.profiles]

    @property
    def is_guest(self):
        """Base user without any specific profile: minimum permissions."""
        return not self.profiles

    @property
    def is_player(self):
        return self.has_profile(Player)

    @property
    def is_coach(self):
        return self.has_profile(Coach)

    @property
    def is_parent(self):
        return self.has_profile(Parent)

    @property
    def is_executive(self):
        return self.has_profile(Executive)

    @property
    def is_club(self):
        return self.has_profile(Club)


class Profile(models.Model):
    """Abstract base for profiles: the PK is the user's id."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        primary_key=True,
        verbose_name=_("user"),
    )

    class Meta:
        abstract = True

    def __str__(self):
        return f"{self._meta.verbose_name}: {self.user}"


class Parent(Profile):
    class Meta(Profile.Meta):
        verbose_name = _("parent")
        verbose_name_plural = _("parents")


class Player(Profile):
    class Position(models.TextChoices):
        GOALKEEPER = "GK", _("Goalkeeper")
        DEFENDER = "DF", _("Defender")
        MIDFIELDER = "MF", _("Midfielder")
        FORWARD = "FW", _("Forward")

    position = models.CharField(_("position"), max_length=2, choices=Position.choices)

    # body data (optional)
    weight = models.DecimalField(
        _("weight (kg)"), max_digits=4, decimal_places=1, null=True, blank=True
    )
    height = models.PositiveSmallIntegerField(_("height (cm)"), null=True, blank=True)

    # PARENT_AUTHORIZES: each player has at most one authorizing parent,
    # a parent can authorize several players.
    parent = models.ForeignKey(
        Parent,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="authorized_players",
        verbose_name=_("parent"),
    )
    authorization_date = models.DateField(_("authorization date"), null=True, blank=True)

    class Meta(Profile.Meta):
        verbose_name = _("player")
        verbose_name_plural = _("players")
        constraints = [
            # parent and authorization_date are either both set or both empty
            models.CheckConstraint(
                condition=(
                    Q(parent__isnull=True, authorization_date__isnull=True)
                    | Q(parent__isnull=False, authorization_date__isnull=False)
                ),
                name="player_authorization_complete",
            ),
        ]


class Coach(Profile):
    class CoachType(models.TextChoices):
        HEAD = "head", _("Head coach")
        ASSISTANT = "assistant", _("Assistant coach")
        GOALKEEPER = "goalkeeper", _("Goalkeeper coach")
        FITNESS = "fitness", _("Fitness coach")
        OTHER = "other", _("Other")

    coach_type = models.CharField(_("coach type"), max_length=10, choices=CoachType.choices)

    class Meta(Profile.Meta):
        verbose_name = _("coach")
        verbose_name_plural = _("coaches")


class Executive(Profile):
    class Meta(Profile.Meta):
        verbose_name = _("executive")
        verbose_name_plural = _("executives")


class Club(Profile):
    name = models.CharField(_("club name"), max_length=200)
    vat_number = models.CharField(_("VAT number"), max_length=11, unique=True)

    class Meta(Profile.Meta):
        verbose_name = _("club")
        verbose_name_plural = _("clubs")

    def __str__(self):
        return self.name
