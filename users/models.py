from django.db import models
from django.contrib.auth.models import AbstractUser
from django.db.models import F, Q
from django.db.models.expressions import Combinable
from django.utils.translation import gettext_lazy as _
from django.core.exceptions import ValidationError
from django.db.models.functions import Coalesce
from datetime import date, datetime
from users.choices import TipoAllenatoreChoices
from django.utils import timezone
from utils.models import WithDateRangeMixin


class User(AbstractUser):
    first_name = models.CharField(_("first name"), max_length=150)
    last_name = models.CharField(_("last name"), max_length=150)
    email = models.EmailField(_("email address"), unique=True)

    weight = models.FloatField(_("weight"), null=True, blank=True)
    height = models.FloatField(_("height"), null=True, blank=True)

    date_birth = models.DateField(_("date birth"))
    parent_email = models.EmailField(_("parent email"), null=True, blank=True)

    REQUIRED_FIELDS = ["email", "first_name", "last_name", "date_birth"]

    def clean(self) -> None:
        today = timezone.localdate()
        birth = self.date_birth

        if birth and not self.parent_email:
            # compare (month, day) instead of building a date: 29 February may not exist
            had_birthday = (today.month, today.day) >= (birth.month, birth.day)
            age = today.year - birth.year - (0 if had_birthday else 1)
            if age < 18:
                raise ValidationError(_("parent email required for non 18+ users"))

        return super().clean()

    def team_at(self, day: date | datetime) -> Team | None:
        if isinstance(day, datetime):
            day = day.date()
        history = self.teamplayerhistory_set.overlapping_date(day).first()  # type: ignore
        return history.team if history else None

class Society(models.Model):
    name = models.CharField(_("name"), max_length=150, unique=True)
    vat_number = models.CharField(_("vat number"), max_length=50)


class SocietyHistory(WithDateRangeMixin):
    society = models.ForeignKey(Society, on_delete=models.CASCADE)
    leader = models.ForeignKey(User, verbose_name=_("leader"), on_delete=models.CASCADE)

    class Meta(WithDateRangeMixin.Meta):
        constraints = [
            *WithDateRangeMixin.Meta.constraints,
            WithDateRangeMixin.no_overlap("society"),
            WithDateRangeMixin.no_overlap("leader"),
        ]


class Team(models.Model):
    society = models.ForeignKey(Society, on_delete=models.CASCADE)
    name = models.CharField(_("name"), max_length=150)

    def players_at(self, day: date) -> models.QuerySet[User]:
        histories = self.teamplayerhistory_set.overlapping_date(day)  # type: ignore
        return User.objects.filter(teamplayerhistory__in=histories)


class TeamPlayerHistory(WithDateRangeMixin):
    player = models.ForeignKey(User, on_delete=models.CASCADE)
    team = models.ForeignKey(Team, on_delete=models.CASCADE)

    class Meta(WithDateRangeMixin.Meta):
        constraints = [
            *WithDateRangeMixin.Meta.constraints,
            WithDateRangeMixin.no_overlap("player"),
        ]


class TeamTrainerHistory(WithDateRangeMixin):
    trainer = models.ForeignKey(User, on_delete=models.CASCADE)
    team = models.ForeignKey(Team, on_delete=models.CASCADE)
    role = models.CharField(choices=TipoAllenatoreChoices.choices)

    class Meta(WithDateRangeMixin.Meta):
        constraints = [
            *WithDateRangeMixin.Meta.constraints,
            WithDateRangeMixin.no_overlap("trainer", "team", "role"),
            WithDateRangeMixin.no_overlap(
                "team", condition=Q(role=TipoAllenatoreChoices.HEAD)
            ),
        ]
