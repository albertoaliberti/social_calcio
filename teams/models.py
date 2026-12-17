"""
Teams and the users' history with them.

From the ER diagrams:
- Team         -> SQUADRA, owned by exactly one Club (SOCIETA_POSSIEDE).
- Registration -> TESSERAMENTO, a user registered as a player with a team.
- Assignment   -> INCARICO, a user working as a coach for a team.
- Directorship -> STORICO_DIRIGENZA, a user running a club as an executive.

These periods are what gives a user their roles: a user has a role while one
of its periods is active (start <= today <= end; no end date = still ongoing).

Overlap rules are PostgreSQL exclusion constraints, so the database enforces
them (also under concurrent requests) and Django shows them as validation
errors in forms (Model.validate_constraints):
- a player has one registration at a time;
- a coach has no overlapping assignments on the same team,
  and a team has one head coach at a time;
- an executive has no overlapping directorships in the same club,
  and a club has one president at a time.
"""

from typing import ClassVar

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateRangeField, RangeBoundary, RangeOperators
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from users.models import Club


class Position(models.TextChoices):
    GOALKEEPER = "GK", _("Goalkeeper")
    DEFENDER = "DF", _("Defender")
    MIDFIELDER = "MF", _("Midfielder")
    FORWARD = "FW", _("Forward")


class CoachType(models.TextChoices):
    HEAD = "head", _("Head coach")
    ASSISTANT = "assistant", _("Assistant coach")
    GOALKEEPER = "goalkeeper", _("Goalkeeper coach")
    FITNESS = "fitness", _("Fitness coach")
    OTHER = "other", _("Other")


class DirectorshipRole(models.TextChoices):
    PRESIDENT = "president", _("President")
    ADMINISTRATOR = "administrator", _("Administrator")


class TeamQuerySet(models.QuerySet):
    def of_user(self, user, day):
        """Teams where the user has a registration or assignment active on `day`."""
        return self.filter(
            Q(pk__in=Registration.objects.active_on(day).filter(player=user).values("team"))
            | Q(pk__in=Assignment.objects.active_on(day).filter(coach=user).values("team"))
        )

    def members(self, day):
        """Users with a registration or assignment active on `day` in these teams."""
        return get_user_model().objects.filter(
            Q(pk__in=Registration.objects.active_on(day).filter(team__in=self).values("player"))
            | Q(pk__in=Assignment.objects.active_on(day).filter(team__in=self).values("coach"))
        )


class Team(models.Model):
    name = models.CharField(_("name"), max_length=100)
    club = models.ForeignKey(Club, on_delete=models.CASCADE, verbose_name=_("club"))

    # typed as the queryset so the type checker sees its custom methods
    objects: ClassVar[TeamQuerySet] = TeamQuerySet.as_manager()  # pyright: ignore[reportAssignmentType, reportIncompatibleVariableOverride]

    class Meta:
        verbose_name = _("team")
        verbose_name_plural = _("teams")

    def __str__(self):
        return self.name


# --- periods -----------------------------------------------------------------

def no_overlap(name, *same_fields, message, condition=None):
    """Exclusion constraint: rows with equal `same_fields` cannot have
    overlapping [start_date, end_date] periods (both ends inclusive)."""
    # PostgreSQL DATERANGE(start, end, '[]'); a NULL end means unbounded.
    period = models.Func(
        "start_date",
        "end_date",
        RangeBoundary(inclusive_upper=True),
        function="DATERANGE",
        output_field=DateRangeField(),
    )
    return ExclusionConstraint(
        name=name,
        expressions=[
            (period, RangeOperators.OVERLAPS),
            *((field, RangeOperators.EQUAL) for field in same_fields),
        ],
        condition=condition,
        # outdated type stubs: the parameter exists since Django 4.1
        violation_error_message=message,  # pyright: ignore[reportCallIssue]
    )


class PeriodQuerySet(models.QuerySet):
    def active_on(self, day):
        """Periods including the given day (both ends inclusive)."""
        return self.filter(
            Q(end_date__isnull=True) | Q(end_date__gte=day), start_date__lte=day
        )

    def current(self):
        """Periods active today."""
        return self.active_on(timezone.localdate())


class Period(models.Model):
    """Abstract base: a time span that may still be ongoing (no end date)."""

    start_date = models.DateField(_("start date"))
    end_date = models.DateField(_("end date"), null=True, blank=True)

    # typed as the queryset so the type checker sees its custom methods
    objects: ClassVar[PeriodQuerySet] = PeriodQuerySet.as_manager()  # pyright: ignore[reportAssignmentType, reportIncompatibleVariableOverride]

    class Meta:
        abstract = True
        constraints = [
            models.CheckConstraint(
                condition=Q(end_date__isnull=True) | Q(end_date__gte=F("start_date")),
                name="%(app_label)s_%(class)s_end_after_start",
            ),
        ]

    def clean(self):
        # Reported on the field so that Django skips the overlap constraints:
        # PostgreSQL cannot even build a date range that ends before it starts.
        super().clean()
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError(
                {"end_date": _("The end date cannot be before the start date.")}
            )


class Registration(Period):
    player = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, verbose_name=_("player")
    )
    team = models.ForeignKey(Team, on_delete=models.CASCADE, verbose_name=_("team"))
    position = models.CharField(_("position"), max_length=2, choices=Position.choices)

    class Meta(Period.Meta):
        verbose_name = _("registration")
        verbose_name_plural = _("registrations")
        constraints = [
            *Period.Meta.constraints,
            no_overlap(
                "registration_no_overlap_player",
                "player",
                message=_("This player already has a registration in this period."),
            ),
        ]

    def __str__(self):
        return f"{self.player} - {self.team}"


class Assignment(Period):
    coach = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, verbose_name=_("coach")
    )
    team = models.ForeignKey(Team, on_delete=models.CASCADE, verbose_name=_("team"))
    coach_type = models.CharField(
        _("coach type"), max_length=10, choices=CoachType.choices
    )

    class Meta(Period.Meta):
        verbose_name = _("assignment")
        verbose_name_plural = _("assignments")
        constraints = [
            *Period.Meta.constraints,
            no_overlap(
                "assignment_no_overlap_coach_team",
                "coach",
                "team",
                message=_("This coach already has an assignment with this team in this period."),
            ),
            no_overlap(
                "assignment_one_head_coach",
                "team",
                condition=Q(coach_type=CoachType.HEAD),
                message=_("This team already has a head coach in this period."),
            ),
        ]

    def __str__(self):
        return f"{self.coach} - {self.team}"


class Directorship(Period):
    executive = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, verbose_name=_("executive")
    )
    club = models.ForeignKey(Club, on_delete=models.CASCADE, verbose_name=_("club"))
    role = models.CharField(_("role"), max_length=13, choices=DirectorshipRole.choices)

    class Meta(Period.Meta):
        verbose_name = _("directorship")
        verbose_name_plural = _("directorships")
        constraints = [
            *Period.Meta.constraints,
            no_overlap(
                "directorship_no_overlap_executive_club",
                "executive",
                "club",
                message=_("This executive already has a role in this club in this period."),
            ),
            no_overlap(
                "directorship_one_president",
                "club",
                condition=Q(role=DirectorshipRole.PRESIDENT),
                message=_("This club already has a president in this period."),
            ),
        ]

    def __str__(self):
        return f"{self.executive} - {self.club}"
