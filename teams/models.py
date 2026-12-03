"""
Teams and their history.

From the ER diagrams:
- Team         -> SQUADRA, owned by exactly one Club (SOCIETA_POSSIEDE).
- Registration -> TESSERAMENTO, a player registered with a team for a period.
- Assignment   -> INCARICO, a coach working for a team for a period.
- Directorship -> STORICO_DIRIGENZA, an executive running a club for a period.

A period with no end date is still ongoing.
"""

from django.db import models
from django.db.models import F, Q
from django.utils.translation import gettext_lazy as _

from users.models import Club, Coach, Executive, Player


class Team(models.Model):
    name = models.CharField(_("name"), max_length=100)
    club = models.ForeignKey(Club, on_delete=models.CASCADE, verbose_name=_("club"))

    class Meta:
        verbose_name = _("team")
        verbose_name_plural = _("teams")

    def __str__(self):
        return self.name


class Period(models.Model):
    """Abstract base: a time span that may still be ongoing (no end date)."""

    start_date = models.DateField(_("start date"))
    end_date = models.DateField(_("end date"), null=True, blank=True)

    class Meta:
        abstract = True
        constraints = [
            models.CheckConstraint(
                condition=Q(end_date__isnull=True) | Q(end_date__gte=F("start_date")),
                name="%(app_label)s_%(class)s_end_after_start",
            ),
        ]


class Registration(Period):
    player = models.ForeignKey(Player, on_delete=models.CASCADE, verbose_name=_("player"))
    team = models.ForeignKey(Team, on_delete=models.CASCADE, verbose_name=_("team"))

    class Meta(Period.Meta):
        verbose_name = _("registration")
        verbose_name_plural = _("registrations")
        constraints = [
            *Period.Meta.constraints,
            # TESSERAMENTO is identified by the player and the start date
            models.UniqueConstraint(
                fields=["player", "start_date"], name="registration_unique_player_start"
            ),
        ]

    def __str__(self):
        return f"{self.player} - {self.team}"


class Assignment(Period):
    coach = models.ForeignKey(Coach, on_delete=models.CASCADE, verbose_name=_("coach"))
    team = models.ForeignKey(Team, on_delete=models.CASCADE, verbose_name=_("team"))

    class Meta(Period.Meta):
        verbose_name = _("assignment")
        verbose_name_plural = _("assignments")
        constraints = [
            *Period.Meta.constraints,
            # INCARICO is identified by the coach and the start date
            models.UniqueConstraint(
                fields=["coach", "start_date"], name="assignment_unique_coach_start"
            ),
        ]

    def __str__(self):
        return f"{self.coach} - {self.team}"


class Directorship(Period):
    class Role(models.TextChoices):
        PRESIDENT = "president", _("President")
        ADMINISTRATOR = "administrator", _("Administrator")

    executive = models.ForeignKey(
        Executive, on_delete=models.CASCADE, verbose_name=_("executive")
    )
    club = models.ForeignKey(Club, on_delete=models.CASCADE, verbose_name=_("club"))
    role = models.CharField(_("role"), max_length=13, choices=Role.choices)

    class Meta(Period.Meta):
        verbose_name = _("directorship")
        verbose_name_plural = _("directorships")
        constraints = [
            *Period.Meta.constraints,
            # STORICO_DIRIGENZA is identified by executive, club and start date
            models.UniqueConstraint(
                fields=["executive", "club", "start_date"],
                name="directorship_unique_executive_club_start",
            ),
        ]

    def __str__(self):
        return f"{self.executive} - {self.club}"
