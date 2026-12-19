from datetime import date
from zoneinfo import ZoneInfo
from django.forms import ValidationError
from django.conf import settings
from django.db import models
from django.db.models import F, Func, Q
from django.db.models.aggregates import Sum
from utils.models import WithDateTimeRangeMixin
from utils.validators import validate_timezone
from users.models import Team
from django.contrib.postgres.fields import ArrayField, RangeOperators
from django.db.models.functions import Cast, Least, Greatest
from django.utils.translation import gettext_lazy as _


# Create your models here.
class Match(WithDateTimeRangeMixin):
    at_home = models.ForeignKey(
        Team,
        on_delete=models.RESTRICT,
        verbose_name=_("at home"),
        related_name="at_home",
    )
    against = models.ForeignKey(
        Team,
        on_delete=models.RESTRICT,
        verbose_name=_("against"),
        related_name="against",
    )
    # where the match is played: start and end are instants, they do not know the place
    timezone = models.CharField(
        _("timezone"), max_length=64, validators=[validate_timezone]
    )

    def local_date(self) -> date:
        """The day of the match in the place where it is played."""
        return self.start.astimezone(ZoneInfo(self.timezone)).date()

    class Meta(WithDateTimeRangeMixin.Meta):
        constraints = [
            *WithDateTimeRangeMixin.Meta.constraints,
            WithDateTimeRangeMixin.no_overlap_expression(
                "no_match_override",
                (
                    (
                        Func(
                            Cast("at_home", models.IntegerField()),
                            Cast("against", models.IntegerField()),
                            template="ARRAY[%(expressions)s]",
                            output_field=ArrayField(models.IntegerField()),
                        ),
                        RangeOperators.OVERLAPS,
                    ),
                ),
            ),
            models.CheckConstraint(
                name='cant_play_against_itself',
                condition=~Q(at_home=F('against'))
            )
        ]


class CalledUpPlayer(models.Model):
    _match = models.ForeignKey(Match, on_delete=models.CASCADE)
    player = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.RESTRICT)

    entry_minute = models.PositiveIntegerField()
    exit_minute = models.PositiveIntegerField()

    def goals(self):
        return CalledUpGoal.objects.filter(called_up_player=self).count()

    def assists(self):
        return CalledUpAssist.objects.filter(called_up_player=self).count()

    def clean(self) -> None:
        # players belongs to a team in the match
        if self.player.team_at(self._match.local_date()) not in (
            self._match.at_home,
            self._match.against,
        ):
            raise ValidationError(
                f"Player {self.player} not in a team of {self._match}"
            )

        return super().clean()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['player', '_match'],
                name='cant_be_called_up_twice'
            ),
            models.CheckConstraint(
                name='end_after_start',
                condition=Q(exit_minute__gte=F('entry_minute'))
            )
        ]


class CalledUpMinuteStat(models.Model):
    called_up_player = models.ForeignKey(CalledUpPlayer, on_delete=models.CASCADE)
    minute = models.PositiveIntegerField()

    class Meta:
        abstract = True


class CalledUpGoal(CalledUpMinuteStat): ...


class CalledUpAssist(CalledUpMinuteStat): ...


class MatchSupervisors(models.Model):
    _match = models.ForeignKey(Match, on_delete=models.CASCADE)
    supervisor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.RESTRICT)

    def clean(self) -> None:
        if (
            Match.objects.filter(
                pk__in=self.supervisor.matchsupervisors_set.exclude(
                    pk=self.pk
                ).values_list("_match__pk", flat=True)
            )
            .overlapping_range(self._match.start, self._match.end) # type: ignore
            .exists()
        ):
            raise ValidationError(
                f"{self.supervisor} already supervise another match at the same time"
            )

        return super().clean()
