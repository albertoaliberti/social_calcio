from django.apps import apps
from django.test import SimpleTestCase

from .models import WithDateRangeMixin


class DateRangeConstraintsTests(SimpleTestCase):
    def test_every_date_range_checks_that_the_end_is_after_the_start(self):
        """A model that sets `constraints` loses the ones of the mixin, unless it repeats them."""
        for model in apps.get_models():
            if issubclass(model, WithDateRangeMixin):
                with self.subTest(model.__name__):
                    names = [constraint.name for constraint in model._meta.constraints]
                    self.assertTrue(any(name.endswith("end_after_start") for name in names), names)
