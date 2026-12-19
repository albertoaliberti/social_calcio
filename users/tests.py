from datetime import date, datetime, timezone
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase

from .models import (
    Society,
    SocietyHistory,
    Team,
    TeamPlayerHistory,
    TeamTrainerHistory,
    TipoAllenatoreChoices,
    User,
)


def day(year, month, day):
    return datetime(year, month, day, tzinfo=timezone.utc)


def create_user(username):
    return User.objects.create_user(
        username,
        f"{username}@example.com",
        "password",
        first_name=username,
        last_name="Test",
        date_birth=date(1980, 1, 1),
    )


class OverlapAssertions:
    """Shared by the tests of every model with a date range: they set `model`."""

    def assertRejected(self, constraint, **fields):
        """The database refuses the row, and because of that constraint."""
        rows_before = self.model.objects.count()
        # atomic(): after an error Postgres refuses any other query in the same transaction
        with self.assertRaisesMessage(IntegrityError, constraint), transaction.atomic():
            self.model.objects.create(**fields)
        self.assertEqual(self.model.objects.count(), rows_before)

    def assertEndMustFollowStart(self, start, before, **fields):
        """The end must be after the start: an equal one would be an empty period."""
        for case, end in {"before": before, "same": start}.items():
            with self.subTest(case):
                self.assertRejected("end_after_start", start=start, end=end, **fields)


class SocietyHistoryOverlapTests(OverlapAssertions, TestCase):
    """Roma is led by Mario for the whole 2024: every test adds a second period."""

    model = SocietyHistory

    def setUp(self):
        self.mario = create_user("mario")
        self.luigi = create_user("luigi")
        self.roma = Society.objects.create(name="Roma", vat_number="1")
        self.lazio = Society.objects.create(name="Lazio", vat_number="2")
        
        SocietyHistory.objects.create(
            society=self.roma, leader=self.mario, start=day(2024, 1, 1), end=day(2025, 1, 1)
        )

    # --- rejected ------------------------------------------------------------

    def test_leader_cannot_lead_two_societies_at_the_same_time(self):
        self.assertRejected(
            "societyhistory_same_leader_no_overlap",
            society=self.lazio, leader=self.mario, start=day(2024, 6, 1), end=day(2025, 6, 1),
        )

    def test_society_cannot_have_two_leaders_at_the_same_time(self):
        self.assertRejected(
            "societyhistory_same_society_no_overlap",
            society=self.roma, leader=self.luigi, start=day(2024, 6, 1), end=day(2025, 6, 1),
        )

    def test_period_inside_another_one_is_an_overlap(self):
        self.assertRejected(
            "societyhistory_same_society_no_overlap",
            society=self.roma, leader=self.luigi, start=day(2024, 3, 1), end=day(2024, 4, 1),
        )

    def test_full_clean_reports_the_overlap(self):
        """Forms and admin show an error instead of crashing."""
        history = SocietyHistory(
            society=self.lazio, leader=self.mario, start=day(2024, 6, 1), end=day(2025, 6, 1)
        )
        with self.assertRaisesMessage(ValidationError, "societyhistory_same_leader_no_overlap"):
            history.full_clean()

    def test_end_must_be_after_the_start(self):
        self.assertEndMustFollowStart(
            date(2024, 6, 1), before=date(2024, 5, 1), society=self.lazio, leader=self.luigi
        )

    def test_open_period_overlaps_an_existing_one(self):
        self.assertRejected(
            "societyhistory_same_society_no_overlap",
            society=self.roma, leader=self.luigi, start=date(2024, 6, 1), end=None,
        )

    def test_open_period_blocks_any_later_one(self):
        """end=None means "still in charge", so even a far period overlaps."""
        SocietyHistory.objects.create(
            society=self.lazio, leader=self.luigi, start=date(2025, 1, 1), end=None
        )
        self.assertRejected(
            "societyhistory_same_society_no_overlap",
            society=self.lazio, leader=self.mario, start=date(2030, 1, 1), end=date(2031, 1, 1),
        )

    def test_full_clean_reports_the_overlap_of_an_open_period(self):
        history = SocietyHistory(
            society=self.lazio, leader=self.mario, start=date(2024, 6, 1), end=None
        )
        with self.assertRaisesMessage(ValidationError, "societyhistory_same_leader_no_overlap"):
            history.full_clean()

    # --- accepted ------------------------------------------------------------

    def test_different_leader_and_society_can_overlap(self):
        SocietyHistory.objects.create(
            society=self.lazio, leader=self.luigi, start=day(2024, 6, 1), end=day(2025, 6, 1)
        )

    def test_new_period_can_start_when_the_previous_one_ends(self):
        """The end is not part of the period: same leader and society, back to back."""
        SocietyHistory.objects.create(
            society=self.roma, leader=self.mario, start=day(2025, 1, 1), end=day(2026, 1, 1)
        )

    def test_open_period_can_start_when_the_previous_one_ends(self):
        SocietyHistory.objects.create(
            society=self.roma, leader=self.luigi, start=date(2025, 1, 1), end=None
        )


class TeamPlayerHistoryOverlapTests(OverlapAssertions, TestCase):
    """Paolo plays for Roma U17 for the whole 2024: every test adds a second period."""

    model = TeamPlayerHistory

    def setUp(self):
        self.paolo = create_user("paolo")
        self.marco = create_user("marco")
        roma = Society.objects.create(name="Roma", vat_number="1")
        self.under_17 = Team.objects.create(society=roma, name="U17")
        self.under_19 = Team.objects.create(society=roma, name="U19")

        TeamPlayerHistory.objects.create(
            player=self.paolo, team=self.under_17, start=date(2024, 1, 1), end=date(2025, 1, 1)
        )

    # --- rejected ------------------------------------------------------------

    def test_end_must_be_after_the_start(self):
        self.assertEndMustFollowStart(
            date(2024, 6, 1), before=date(2024, 5, 1), player=self.marco, team=self.under_17
        )

    def test_player_cannot_be_in_two_teams_at_the_same_time(self):
        self.assertRejected(
            "teamplayerhistory_same_player_no_overlap",
            player=self.paolo, team=self.under_19, start=date(2024, 6, 1), end=date(2025, 6, 1),
        )

    def test_open_period_blocks_any_later_one(self):
        TeamPlayerHistory.objects.create(
            player=self.marco, team=self.under_17, start=date(2024, 1, 1), end=None
        )
        self.assertRejected(
            "teamplayerhistory_same_player_no_overlap",
            player=self.marco, team=self.under_19, start=date(2030, 1, 1), end=date(2031, 1, 1),
        )

    # --- accepted ------------------------------------------------------------

    def test_team_can_have_many_players_at_the_same_time(self):
        TeamPlayerHistory.objects.create(
            player=self.marco, team=self.under_17, start=date(2024, 1, 1), end=date(2025, 1, 1)
        )

    def test_player_can_change_team_when_the_previous_period_ends(self):
        TeamPlayerHistory.objects.create(
            player=self.paolo, team=self.under_19, start=date(2025, 1, 1), end=None
        )


class TeamTrainerHistoryOverlapTests(OverlapAssertions, TestCase):
    """Carlo is the head coach of Roma U17 for the whole 2024: every test adds a second period."""

    model = TeamTrainerHistory
    Role = TipoAllenatoreChoices

    def setUp(self):
        self.carlo = create_user("carlo")
        self.anna = create_user("anna")
        roma = Society.objects.create(name="Roma", vat_number="1")
        self.under_17 = Team.objects.create(society=roma, name="U17")
        self.under_19 = Team.objects.create(society=roma, name="U19")

        TeamTrainerHistory.objects.create(
            trainer=self.carlo, team=self.under_17, role=self.Role.HEAD,
            start=date(2024, 1, 1), end=date(2025, 1, 1),
        )

    # --- rejected ------------------------------------------------------------

    def test_end_must_be_after_the_start(self):
        self.assertEndMustFollowStart(
            date(2024, 6, 1), before=date(2024, 5, 1),
            trainer=self.anna, team=self.under_17, role=self.Role.ASSISTANT,
        )

    def test_trainer_cannot_have_the_same_role_twice_in_a_team(self):
        # not HEAD: that would also break the "one head coach" constraint
        TeamTrainerHistory.objects.create(
            trainer=self.anna, team=self.under_17, role=self.Role.ASSISTANT,
            start=date(2024, 1, 1), end=date(2025, 1, 1),
        )
        self.assertRejected(
            "teamtrainerhistory_same_trainer_team_role_no_overlap",
            trainer=self.anna, team=self.under_17, role=self.Role.ASSISTANT,
            start=date(2024, 6, 1), end=date(2025, 6, 1),
        )

    def test_team_cannot_have_two_head_coaches_at_the_same_time(self):
        self.assertRejected(
            "teamtrainerhistory_same_team_no_overlap",
            trainer=self.anna, team=self.under_17, role=self.Role.HEAD,
            start=date(2024, 6, 1), end=date(2025, 6, 1),
        )

    def test_open_period_blocks_any_later_one(self):
        TeamTrainerHistory.objects.create(
            trainer=self.anna, team=self.under_17, role=self.Role.ASSISTANT,
            start=date(2024, 1, 1), end=None,
        )
        self.assertRejected(
            "teamtrainerhistory_same_trainer_team_role_no_overlap",
            trainer=self.anna, team=self.under_17, role=self.Role.ASSISTANT,
            start=date(2030, 1, 1), end=date(2031, 1, 1),
        )

    def test_full_clean_rejects_an_unknown_role(self):
        """choices are checked by full_clean() only, not by the database."""
        history = TeamTrainerHistory(
            trainer=self.anna, team=self.under_17, role="unknown", start=date(2024, 1, 1)
        )
        with self.assertRaises(ValidationError) as error:
            history.full_clean()
        self.assertEqual(list(error.exception.message_dict), ["role"])

    # --- accepted ------------------------------------------------------------

    def test_trainer_can_have_two_roles_in_the_same_team(self):
        TeamTrainerHistory.objects.create(
            trainer=self.carlo, team=self.under_17, role=self.Role.FITNESS,
            start=date(2024, 1, 1), end=date(2025, 1, 1),
        )

    def test_trainer_can_have_the_same_role_in_two_teams(self):
        TeamTrainerHistory.objects.create(
            trainer=self.carlo, team=self.under_19, role=self.Role.HEAD,
            start=date(2024, 1, 1), end=date(2025, 1, 1),
        )

    def test_team_can_have_two_assistants_at_the_same_time(self):
        """Only the head coach is unique in a team."""
        for trainer in (self.carlo, self.anna):
            TeamTrainerHistory.objects.create(
                trainer=trainer, team=self.under_17, role=self.Role.ASSISTANT,
                start=date(2024, 1, 1), end=date(2025, 1, 1),
            )

    def test_head_coach_can_be_replaced_when_the_previous_period_ends(self):
        TeamTrainerHistory.objects.create(
            trainer=self.anna, team=self.under_17, role=self.Role.HEAD,
            start=date(2025, 1, 1), end=None,
        )

    def test_same_role_can_start_again_when_the_previous_period_ends(self):
        TeamTrainerHistory.objects.create(
            trainer=self.carlo, team=self.under_17, role=self.Role.HEAD,
            start=date(2025, 1, 1), end=None,
        )


class TeamAtTests(TestCase):
    """Paolo moves from U17 to U19 on 1 January 2025."""

    def setUp(self):
        self.paolo = create_user("paolo")
        society = Society.objects.create(name="Roma", vat_number="1")
        self.under_17 = Team.objects.create(society=society, name="U17")
        self.under_19 = Team.objects.create(society=society, name="U19")
        TeamPlayerHistory.objects.create(
            player=self.paolo, team=self.under_17, start=date(2024, 1, 1), end=date(2025, 1, 1)
        )
        TeamPlayerHistory.objects.create(
            player=self.paolo, team=self.under_19, start=date(2025, 1, 1), end=None
        )

    def test_team_at(self):
        self.assertIsNone(self.paolo.team_at(date(2023, 12, 31)))
        self.assertEqual(self.paolo.team_at(date(2024, 12, 31)), self.under_17)
        self.assertEqual(self.paolo.team_at(date(2025, 1, 1)), self.under_19)

    def test_players_at(self):
        self.assertEqual(list(self.under_17.players_at(date(2024, 12, 31))), [self.paolo])
        self.assertEqual(list(self.under_17.players_at(date(2025, 1, 1))), [])


class ParentEmailTests(TestCase):
    def check(self, birth, today, parent_email=None):
        with patch("users.models.timezone.localdate", return_value=today):
            User(date_birth=birth, parent_email=parent_email).clean()

    def test_required_until_the_day_before_the_18th_birthday(self):
        with self.assertRaisesMessage(ValidationError, "parent email required"):
            self.check(date(2008, 5, 10), today=date(2026, 5, 9))
        self.check(date(2008, 5, 10), today=date(2026, 5, 9), parent_email="p@example.com")
        self.check(date(2008, 5, 10), today=date(2026, 5, 10))

    def test_works_on_29_february(self):
        self.check(date(2000, 1, 1), today=date(2028, 2, 29))


class AccountTests(TestCase):
    def test_email_is_unique(self):
        create_user("mario")
        with self.assertRaisesMessage(IntegrityError, "email"), transaction.atomic():
            User.objects.create_user(
                "luigi", "mario@example.com", "password",
                first_name="Luigi", last_name="Test", date_birth=date(1980, 1, 1),
            )

    def test_createsuperuser(self):
        """It breaks when REQUIRED_FIELDS names a field that does not exist."""
        call_command(
            "createsuperuser", interactive=False, verbosity=0, username="admin",
            email="admin@example.com", first_name="Ada", last_name="Test",
            date_birth="1980-01-01",
        )
        self.assertTrue(User.objects.get(username="admin").is_superuser)
