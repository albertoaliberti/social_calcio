from datetime import date

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from users.models import Club, User

from .models import (
    Assignment,
    CoachType,
    Directorship,
    DirectorshipRole,
    Position,
    Registration,
    Team,
)


def make_user(username):
    return User.objects.create_user(
        username,
        f"{username}@example.com",
        "pw",
        first_name=username.capitalize(),
        last_name="Test",
        birth_date=date(2000, 1, 1),
        gender=User.Gender.MALE,
    )


class PeriodRulesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.club = Club.objects.create(user=make_user("club"), name="FC", vat_number="1")
        cls.other_club = Club.objects.create(user=make_user("club2"), name="AC", vat_number="2")
        cls.u15 = Team.objects.create(name="U15", club=cls.club)
        cls.u17 = Team.objects.create(name="U17", club=cls.club)
        cls.mario = make_user("mario")
        cls.luca = make_user("luca")

    def assertInvalid(self, obj):
        """Rejected both by validation (forms/admin) and by the database."""
        with self.assertRaises(ValidationError):
            obj.full_clean()
        with self.assertRaises(IntegrityError), transaction.atomic():
            obj.save()

    def registration(self, start, end=None, team=None):
        return Registration(
            player=self.mario, team=team or self.u15, position=Position.FORWARD,
            start_date=start, end_date=end,
        )

    def assignment(self, coach, team, coach_type, start, end=None):
        return Assignment(
            coach=coach, team=team, coach_type=coach_type, start_date=start, end_date=end
        )

    def directorship(self, executive, club, role, start, end=None):
        return Directorship(
            executive=executive, club=club, role=role, start_date=start, end_date=end
        )

    # --- registration: one at a time per player ------------------------------

    def test_registration_overlap_rejected(self):
        self.registration(date(2024, 7, 1), date(2025, 6, 30)).save()
        self.assertInvalid(self.registration(date(2025, 1, 1), team=self.u17))

    def test_registration_open_period_blocks_later_ones(self):
        self.registration(date(2024, 7, 1)).save()  # still ongoing
        self.assertInvalid(self.registration(date(2030, 1, 1), team=self.u17))

    def test_registration_end_date_is_inclusive(self):
        self.registration(date(2024, 7, 1), date(2025, 6, 30)).save()
        self.assertInvalid(self.registration(date(2025, 6, 30), team=self.u17))
        consecutive = self.registration(date(2025, 7, 1), team=self.u17)
        consecutive.full_clean()
        consecutive.save()

    def test_end_before_start_is_a_validation_error(self):
        self.assertInvalid(self.registration(date(2025, 1, 1), date(2024, 1, 1)))

    # --- assignment ----------------------------------------------------------

    def test_coach_can_train_several_teams(self):
        self.assignment(self.luca, self.u15, CoachType.HEAD, date(2025, 9, 1)).save()
        other_team = self.assignment(self.luca, self.u17, CoachType.HEAD, date(2025, 9, 1))
        other_team.full_clean()
        other_team.save()

    def test_coach_no_overlap_on_same_team(self):
        self.assignment(self.luca, self.u15, CoachType.ASSISTANT, date(2025, 9, 1)).save()
        self.assertInvalid(
            self.assignment(self.luca, self.u15, CoachType.FITNESS, date(2026, 1, 1))
        )

    def test_one_head_coach_per_team(self):
        self.assignment(self.luca, self.u15, CoachType.HEAD, date(2025, 9, 1)).save()
        self.assertInvalid(self.assignment(self.mario, self.u15, CoachType.HEAD, date(2026, 1, 1)))
        assistant = self.assignment(self.mario, self.u15, CoachType.ASSISTANT, date(2026, 1, 1))
        assistant.full_clean()
        assistant.save()

    # --- directorship --------------------------------------------------------

    def test_executive_no_overlap_in_same_club(self):
        self.directorship(self.luca, self.club, DirectorshipRole.ADMINISTRATOR, date(2020, 1, 1)).save()
        self.assertInvalid(
            self.directorship(self.luca, self.club, DirectorshipRole.PRESIDENT, date(2021, 1, 1))
        )
        other_club = self.directorship(
            self.luca, self.other_club, DirectorshipRole.PRESIDENT, date(2021, 1, 1)
        )
        other_club.full_clean()
        other_club.save()

    def test_one_president_per_club(self):
        self.directorship(self.luca, self.club, DirectorshipRole.PRESIDENT, date(2020, 1, 1)).save()
        self.assertInvalid(
            self.directorship(self.mario, self.club, DirectorshipRole.PRESIDENT, date(2021, 1, 1))
        )
        administrator = self.directorship(
            self.mario, self.club, DirectorshipRole.ADMINISTRATOR, date(2021, 1, 1)
        )
        administrator.full_clean()
        administrator.save()

    # --- roles derived from periods ------------------------------------------

    def test_roles_follow_current_periods(self):
        self.registration(date(2015, 1, 1), date(2024, 6, 30)).save()
        self.assertFalse(self.mario.is_player)
        self.assignment(self.mario, self.u15, CoachType.HEAD, date(2024, 7, 1)).save()
        self.assertTrue(self.mario.is_coach)
        self.assertFalse(self.mario.is_guest)
        self.assertTrue(self.luca.is_guest)
