"""
Matches between teams and the people taking part in them.

From the ER diagrams:
- Match       -> PARTITA (GIOCA_IN_CASA, GIOCA_CONTRO). The status (scheduled,
                 live, finished) is derived from kickoff and end: a postponed
                 match just gets a new date, a cancelled one is deleted.
- MatchCoach  -> HA_SUPERVISIONATO_PARTITA, a coach on the bench.
- MatchPlayer -> STAT_GIOC_PARTITA. Before kickoff it is the squad called up
                 (minute_in 0 = starter), afterwards it holds the player's stats.

Rules on a single table are database constraints. Rules that need other tables
(being registered/assigned with one of the teams on the match day, not being in
two matches at the same time) are in clean(). Dates are in UTC.
"""

from datetime import timedelta

from django.conf import settings
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import ArrayField, DateTimeRangeField, RangeOperators
from django.contrib.postgres.indexes import OpClass
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Cast
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from notifications.models import Notifiable
from teams.models import Assignment, Registration, Team

DEFAULT_MATCH_DURATION = timedelta(hours=2)


class MatchStatus(models.TextChoices):
    SCHEDULED = "scheduled", _("Scheduled")
    LIVE = "live", _("Live")
    FINISHED = "finished", _("Finished")


class Match(Notifiable):
    home_team = models.ForeignKey(
        Team, on_delete=models.CASCADE, related_name="home_matches", verbose_name=_("home team")
    )
    away_team = models.ForeignKey(
        Team, on_delete=models.CASCADE, related_name="away_matches", verbose_name=_("away team")
    )
    kickoff = models.DateTimeField(_("kickoff"))
    end = models.DateTimeField(
        _("end"), blank=True, help_text=_("Leave empty for kickoff + 2 hours.")
    )
    home_score = models.PositiveSmallIntegerField(_("home score"), default=0)
    away_score = models.PositiveSmallIntegerField(_("away score"), default=0)

    class Meta(Notifiable.Meta):
        verbose_name = _("match")
        verbose_name_plural = _("matches")
        constraints = [
            models.CheckConstraint(
                condition=~Q(home_team=F("away_team")),
                name="match_different_teams",
                violation_error_message=_("A team cannot play against itself."),
            ),
            models.CheckConstraint(
                condition=Q(end__gt=F("kickoff")),
                name="match_end_after_kickoff",
            ),
            # A team cannot play two matches at the same time: the two teams of a
            # match, as an integer array, must not share a team with an
            # overlapping match ('&&' on arrays needs the intarray extension).
            ExclusionConstraint(
                name="match_no_overlap_team",
                expressions=[
                    (
                        OpClass(
                            models.Func(
                                Cast("home_team", models.IntegerField()),
                                Cast("away_team", models.IntegerField()),
                                function="ARRAY",
                                template="%(function)s[%(expressions)s]",
                                output_field=ArrayField(models.IntegerField()),
                            ),
                            name="gist__int_ops",
                        ),
                        RangeOperators.OVERLAPS,
                    ),
                    (
                        models.Func(
                            "kickoff",
                            "end",
                            function="TSTZRANGE",
                            output_field=DateTimeRangeField(),
                        ),
                        RangeOperators.OVERLAPS,
                    ),
                ],
                # outdated type stubs: the parameter exists since Django 4.1
                violation_error_message=_(  # pyright: ignore[reportCallIssue]
                    "One of these teams already has a match at this time."
                ),
            ),
        ]

    def __str__(self):
        return f"{self.home_team} - {self.away_team}"

    def clean(self):
        super().clean()
        if self.kickoff and not self.end:
            self.end = self.kickoff + DEFAULT_MATCH_DURATION
        # Reported on the field so that Django skips the overlap constraint:
        # PostgreSQL cannot build a time range that ends before it starts.
        if self.kickoff and self.end and self.end <= self.kickoff:
            raise ValidationError({"end": _("The end must be after the kickoff.")})

    def save(self, *args, **kwargs):
        if not self.end:
            self.end = self.kickoff + DEFAULT_MATCH_DURATION
        super().save(*args, **kwargs)

    def notification_recipients(self):
        """Players and coaches of both teams on the match day."""
        teams = Team.objects.filter(Q(home_matches=self) | Q(away_matches=self))
        return teams.members(timezone.localdate(self.kickoff)).filter(notify_matches=True)

    @property
    def status(self):
        now = timezone.now()
        if now < self.kickoff:
            return MatchStatus.SCHEDULED
        if now < self.end:
            return MatchStatus.LIVE
        return MatchStatus.FINISHED


class MatchParticipant(models.Model):
    """Abstract base: a user taking part in a match (coach or player)."""

    match = models.ForeignKey(Match, on_delete=models.CASCADE, verbose_name=_("match"))

    class Meta:
        abstract = True

    def validate_participation(self, periods, participations, not_member_message, overlap_message):
        """Check the person against the match.

        periods: the person's registrations or assignments;
        participations: the person's rows in this same table.
        """
        try:
            match = self.match
        except Match.DoesNotExist:
            return  # missing match: reported by the field validation
        if not match.kickoff or not match.end:
            return  # invalid match: reported on the match itself

        # <fk>_id attributes are created by Django: unknown to the type checker
        teams = [match.home_team_id, match.away_team_id]  # pyright: ignore[reportAttributeAccessIssue]
        match_day = timezone.localdate(match.kickoff)
        if not periods.active_on(match_day).filter(team__in=teams).exists():
            raise ValidationError(not_member_message)

        overlapping = participations.filter(
            match__kickoff__lt=match.end, match__end__gt=match.kickoff
        )
        if match.pk:
            overlapping = overlapping.exclude(match=match)
        if overlapping.exists():
            raise ValidationError(overlap_message)


class MatchCoach(MatchParticipant):
    coach = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, verbose_name=_("coach")
    )

    class Meta(MatchParticipant.Meta):
        verbose_name = _("match coach")
        verbose_name_plural = _("match coaches")
        constraints = [
            models.UniqueConstraint(
                fields=["match", "coach"],
                name="matchcoach_unique_match_coach",
                violation_error_message=_("This coach is already in this match."),
            ),
        ]

    def __str__(self):
        return f"{self.coach} - {self.match}"

    def clean(self):
        super().clean()
        coach_id = self.coach_id  # pyright: ignore[reportAttributeAccessIssue]
        if coach_id:
            self.validate_participation(
                Assignment.objects.filter(coach=coach_id),
                MatchCoach.objects.filter(coach=coach_id),
                _("This coach has no assignment with these teams on the match day."),
                _("This coach is already in another match at the same time."),
            )


class MatchPlayer(MatchParticipant):
    player = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, verbose_name=_("player")
    )
    goals = models.PositiveSmallIntegerField(_("goals"), default=0)
    assists = models.PositiveSmallIntegerField(_("assists"), default=0)
    minute_in = models.PositiveSmallIntegerField(
        _("minute in"), null=True, blank=True, help_text=_("0 = starter, empty = on the bench.")
    )
    minute_out = models.PositiveSmallIntegerField(
        _("minute out"), null=True, blank=True, help_text=_("Empty = until the end.")
    )

    class Meta(MatchParticipant.Meta):
        verbose_name = _("match player")
        verbose_name_plural = _("match players")
        constraints = [
            models.UniqueConstraint(
                fields=["match", "player"],
                name="matchplayer_unique_match_player",
                violation_error_message=_("This player is already in this match."),
            ),
            models.CheckConstraint(
                condition=Q(minute_out__isnull=True)
                | Q(minute_in__isnull=False, minute_out__gte=F("minute_in")),
                name="matchplayer_out_after_in",
                violation_error_message=_(
                    "A player can only go out after coming in."
                ),
            ),
            models.CheckConstraint(
                condition=Q(minute_in__isnull=False) | Q(goals=0, assists=0),
                name="matchplayer_stats_only_if_played",
                violation_error_message=_(
                    "A player who did not play cannot have goals or assists."
                ),
            ),
        ]

    def __str__(self):
        return f"{self.player} - {self.match}"

    def clean(self):
        super().clean()
        player_id = self.player_id  # pyright: ignore[reportAttributeAccessIssue]
        if player_id:
            self.validate_participation(
                Registration.objects.filter(player=player_id),
                MatchPlayer.objects.filter(player=player_id),
                _("This player is not registered with these teams on the match day."),
                _("This player is already in another match at the same time."),
            )

    @property
    def is_starter(self):
        return self.minute_in == 0
