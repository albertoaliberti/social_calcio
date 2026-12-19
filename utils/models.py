from datetime import date, datetime

from django.contrib.postgres.constraints import ExclusionConstraint
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Func, F, Q
from django.contrib.postgres.fields import RangeOperators
from django.utils.translation import gettext_lazy as _
from django.contrib.postgres.lookups import Overlap, DataContains


# Create your models here.
class WithDateRangeMixin(models.Model):
    start = models.DateField(_("start"))
    end = models.DateField(_("end"), null=True, blank=True)
    include_time = False

    class Meta:
        abstract = True
        constraints = [
            models.CheckConstraint(
                condition=Q(end__gt=F('start')),
                name='%(class)s_end_after_start'
            )
        ]

    @classmethod
    def no_overlap(cls, *fields: str, condition=None):
        return cls.no_overlap_expression(
            name=f"%(class)s_same_{'_'.join(fields)}_no_overlap",
            expressions=((field, RangeOperators.EQUAL) for field in fields),
            condition=condition,
        )

    @classmethod
    def no_overlap_expression(cls, name, expressions, condition=None):
        return ExclusionConstraint(
            name=name,
            expressions=[
                *expressions,
                (
                    cls.daterange(),
                    RangeOperators.OVERLAPS,
                ),
            ],
            condition=condition,
        )

    @classmethod
    def daterange(
        cls,
        start: F | date | datetime = F("start"),
        end: F | date | datetime | None = F("end"),
    ):
        return Func(
            start, end, function="tstzrange" if cls.include_time else "daterange"
        )

    class Manager(models.QuerySet):
        def overlapping_date(self, moment: date | datetime):
            """A date for DateField ranges, an aware datetime for DateTimeField ones."""
            return self.filter(DataContains(self.model.daterange(), moment))

        def overlapping_range(
            self, date_from: date | datetime, date_to: date | datetime | None
        ):
            return self.filter(
                Overlap(
                    self.model.daterange(),
                    self.model.daterange(date_from, date_to),
                )
            )

    objects = Manager.as_manager()


class WithDateTimeRangeMixin(WithDateRangeMixin):
    start = models.DateTimeField(_("start"))
    end = models.DateTimeField(_("end"), null=True, blank=True)

    include_time = True

    class Meta(WithDateRangeMixin.Meta):
        abstract = True
