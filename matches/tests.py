from datetime import date, datetime, timedelta, timezone as dt_timezone

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from teams.models import Assignment, CoachType, Position, Registration, Team
from teams.tests import make_user
from users.models import Club

from .models import DEFAULT_MATCH_DURATION, Match, MatchCoach, MatchPlayer, MatchStatus


def at(day, hour):
    return datetime(2025, 10, day, hour, tzinfo=dt_timezone.utc)


class MatchTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        club = Club.objects.create(user=make_user("club"), name="FC", vat_number="1")
        cls.home = Team.objects.create(name="Home", club=club)
        cls.away = Team.objects.create(name="Away", club=club)
        cls.third = Team.objects.create(name="Third", club=club)

        cls.coach = make_user("coach")
        Assignment.objects.create(
            coach=cls.coach, team=cls.home, coach_type=CoachType.HEAD, start_date=date(2025, 7, 1)
        )
        Assignment.objects.create(
            coach=cls.coach, team=cls.third, coach_type=CoachType.HEAD, start_date=date(2025, 7, 1)
        )
        cls.player = make_user("player")
        Registration.objects.create(
            player=cls.player, team=cls.home, position=Position.FORWARD, start_date=date(2025, 7, 1)
        )

        cls.match = Match.objects.create(home_team=cls.home, away_team=cls.away, kickoff=at(5, 15))

    def assertInvalid(self, obj):
        """Rejected by validation (forms/admin)."""
        with self.assertRaises(ValidationError):
            obj.full_clean()

    def assertRejectedByDatabase(self, obj):
        with self.assertRaises(IntegrityError), transaction.atomic():
            obj.save()


class MatchRulesTests(MatchTestCase):
    def test_default_end(self):
        self.assertEqual(self.match.end, self.match.kickoff + DEFAULT_MATCH_DURATION)

    def test_team_cannot_play_itself(self):
        match = Match(home_team=self.home, away_team=self.home, kickoff=at(12, 15))
        self.assertInvalid(match)
        self.assertRejectedByDatabase(match)

    def test_end_before_kickoff_is_a_field_error(self):
        match = Match(home_team=self.away, away_team=self.third, kickoff=at(12, 15), end=at(12, 14))
        with self.assertRaises(ValidationError) as error:
            match.full_clean()
        self.assertIn("end", error.exception.message_dict)

    def test_team_cannot_play_overlapping_matches(self):
        # Home plays 15-17; here it is the away team from 16.
        overlapping = Match(home_team=self.third, away_team=self.home, kickoff=at(5, 16))
        self.assertInvalid(overlapping)
        self.assertRejectedByDatabase(overlapping)

    def test_consecutive_matches_are_allowed(self):
        later = Match(home_team=self.third, away_team=self.home, kickoff=at(5, 17))
        later.full_clean()
        later.save()

    def test_other_teams_can_play_at_the_same_time(self):
        other_club = Club.objects.create(user=make_user("club2"), name="AC", vat_number="2")
        a = Team.objects.create(name="A", club=other_club)
        b = Team.objects.create(name="B", club=other_club)
        same_time = Match(home_team=a, away_team=b, kickoff=at(5, 15))
        same_time.full_clean()
        same_time.save()

    def test_status_from_time(self):
        now = timezone.now()
        future = Match(kickoff=now + timedelta(days=1), end=now + timedelta(days=1, hours=2))
        live = Match(kickoff=now - timedelta(minutes=30), end=now + timedelta(hours=1))
        self.assertEqual(future.status, MatchStatus.SCHEDULED)
        self.assertEqual(live.status, MatchStatus.LIVE)
        self.assertEqual(self.match.status, MatchStatus.FINISHED)


class MatchCoachTests(MatchTestCase):
    def test_assigned_coach_is_valid(self):
        MatchCoach(match=self.match, coach=self.coach).full_clean()

    def test_coach_without_assignment_is_rejected(self):
        self.assertInvalid(MatchCoach(match=self.match, coach=make_user("nobody")))

    def test_coach_twice_in_the_same_match(self):
        MatchCoach.objects.create(match=self.match, coach=self.coach)
        duplicate = MatchCoach(match=self.match, coach=self.coach)
        self.assertInvalid(duplicate)
        self.assertRejectedByDatabase(duplicate)

    def test_coach_in_overlapping_matches(self):
        MatchCoach.objects.create(match=self.match, coach=self.coach)
        other_club = Club.objects.create(user=make_user("club2"), name="AC", vat_number="2")
        rival = Team.objects.create(name="Rival", club=other_club)
        # The coach also trains Third, which plays at the same time.
        overlapping = Match.objects.create(home_team=self.third, away_team=rival, kickoff=at(5, 16))
        self.assertInvalid(MatchCoach(match=overlapping, coach=self.coach))

        later = Match.objects.create(home_team=self.third, away_team=rival, kickoff=at(6, 15))
        MatchCoach(match=later, coach=self.coach).full_clean()


class MatchPlayerTests(MatchTestCase):
    def test_registered_player_called_up(self):
        starter = MatchPlayer(match=self.match, player=self.player, minute_in=0)
        starter.full_clean()
        self.assertTrue(starter.is_starter)
        self.assertFalse(MatchPlayer(match=self.match, player=self.player).is_starter)

    def test_unregistered_player_is_rejected(self):
        self.assertInvalid(MatchPlayer(match=self.match, player=make_user("nobody")))

    def test_registration_must_cover_the_match_day(self):
        early = Match.objects.create(home_team=self.home, away_team=self.away, kickoff=datetime(
            2025, 6, 30, 15, tzinfo=dt_timezone.utc
        ))
        self.assertInvalid(MatchPlayer(match=early, player=self.player))

    def test_out_before_in_is_rejected(self):
        stats = MatchPlayer(match=self.match, player=self.player, minute_in=60, minute_out=30)
        self.assertInvalid(stats)
        self.assertRejectedByDatabase(stats)

    def test_out_without_in_is_rejected(self):
        stats = MatchPlayer(match=self.match, player=self.player, minute_out=30)
        self.assertInvalid(stats)
        self.assertRejectedByDatabase(stats)

    def test_goals_only_if_played(self):
        bench = MatchPlayer(match=self.match, player=self.player, goals=1)
        self.assertInvalid(bench)
        self.assertRejectedByDatabase(bench)
        MatchPlayer(match=self.match, player=self.player, minute_in=57, goals=1).full_clean()
