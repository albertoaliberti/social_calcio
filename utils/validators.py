from zoneinfo import available_timezones

from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _


def validate_timezone(value: str) -> None:
    """Accept only names like "Europe/Rome": an offset like "+02:00" ignores daylight saving."""
    if value not in available_timezones():
        raise ValidationError(_("unknown timezone"))
