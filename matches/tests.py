from datetime import date, datetime, timezone

from django.core.exceptions import ValidationError
from django.db.models import RestrictedError
from django.test import TestCase

from users.models import Society, Team, TeamPlayerHistory
from users.tests import OverlapAssertions, create_user

from .models import CalledUpAssist, CalledUpGoal, CalledUpPlayer, Match, MatchSupervisors

MATCH_CONSTRAINT = "no_match_override"
ROME = "Europe/Rome"
NEW_YORK = "America/New_York"


def at(hour, minute=0):
    return datetime(2024, 5, 5, hour, minute, tzinfo=timezone.utc)


def new_match(**fields):
    return Match(**{"timezone": ROME, **fields})


def create_match(**fields):
    match = new_match(**fields)
    match.save()
    return match


# Every way a second period can meet the one from 15:00 to 17:00
OVERLAPPING = {
    "same time": (at(15), at(17)),
    "starts before, ends during": (at(14), at(16)),
    "starts during, ends after": (at(16), at(18)),
    "inside": (at(15, 30), at(16, 30)),
    "contains it": (at(14), at(18)),
    "same start, ends before": (at(15), at(16)),
    "same end, starts after": (at(16), at(17)),
    "starts before, no end": (at(14), None),
    "starts during, no end": (at(16), None),
}
# The end is not part of the period: 15:00-17:00 and 17:00-19:00 do not overlap
SEPARATE = {
    "ends long before": (at(10), at(12)),
    "ends when it starts": (at(13), at(15)),
    "starts when it ends": (at(17), at(19)),
    "starts long after": (at(20), at(22)),
    "starts when it ends, no end": (at(17), None),
}


class MatchTestCase(OverlapAssertions, TestCase):
    """Roma - Lazio is played from 15:00 to 17:00."""

    def setUp(self):
        society = Society.objects.create(name="Club", vat_number="1")
        self.roma, self.lazio, self.napoli, self.milan, self.inter = (
            Team.objects.create(society=society, name=name)
            for name in ("Roma", "Lazio", "Napoli", "Milan", "Inter")
        )
        self.match = create_match(
            at_home=self.roma, against=self.lazio, start=at(15), end=at(17)
        )


class MatchOverlapTests(MatchTestCase):
    """A team cannot play two matches at the same time."""

    model = Match

    def assertAllRejected(self, at_home, against):
        for case, (start, end) in OVERLAPPING.items():
            with self.subTest(case):
                self.assertRejected(
                    MATCH_CONSTRAINT, at_home=at_home, against=against, start=start, end=end
                )

    # --- rejected ------------------------------------------------------------

    def test_same_teams(self):
        self.assertAllRejected(self.roma, self.lazio)

    def test_same_teams_swapped(self):
        self.assertAllRejected(self.lazio, self.roma)

    def test_home_team_plays_at_home_against_another_team(self):
        self.assertAllRejected(self.roma, self.napoli)

    def test_home_team_plays_away_against_another_team(self):
        self.assertAllRejected(self.napoli, self.roma)

    def test_away_team_plays_at_home_against_another_team(self):
        self.assertAllRejected(self.lazio, self.napoli)

    def test_away_team_plays_away_against_another_team(self):
        self.assertAllRejected(self.napoli, self.lazio)

    def test_end_must_be_after_the_start(self):
        self.assertEndMustFollowStart(
            at(15), before=at(14), at_home=self.milan, against=self.inter, timezone=ROME
        )

    def test_team_cannot_play_against_itself(self):
        self.assertRejected(
            "violates check constraint",
            at_home=self.milan, against=self.milan, start=at(15), end=at(17), timezone=ROME,
        )

    def test_match_without_end_blocks_any_later_one(self):
        create_match(at_home=self.milan, against=self.inter, start=at(10), end=None)
        self.assertRejected(
            MATCH_CONSTRAINT, at_home=self.milan, against=self.inter, start=at(20), end=at(22)
        )

    def test_full_clean_reports_the_overlap(self):
        """Forms and admin show an error instead of crashing."""
        for case, (start, end) in OVERLAPPING.items():
            with self.subTest(case), self.assertRaisesMessage(ValidationError, MATCH_CONSTRAINT):
                new_match(at_home=self.roma, against=self.lazio, start=start, end=end).full_clean()

    # --- accepted ------------------------------------------------------------

    def test_same_teams_at_another_time(self):
        for case, (start, end) in SEPARATE.items():
            with self.subTest(case):
                match = new_match(at_home=self.roma, against=self.lazio, start=start, end=end)
                match.full_clean()
                match.save()
                match.delete()

    def test_other_teams_at_the_same_time(self):
        for case, (start, end) in OVERLAPPING.items():
            with self.subTest(case):
                match = new_match(at_home=self.milan, against=self.inter, start=start, end=end)
                match.full_clean()
                match.save()
                match.delete()

    def test_match_does_not_overlap_itself(self):
        self.match.end = at(18)
        self.match.full_clean()
        self.match.save()


class OverlappingRangeTests(MatchTestCase):
    """Match.objects.overlapping_range() follows the same rules as the constraint."""

    def test_finds_the_overlapping_match(self):
        for case, (start, end) in OVERLAPPING.items():
            if end is not None:
                with self.subTest(case):
                    self.assertEqual(list(Match.objects.overlapping_range(start, end)), [self.match])

    def test_ignores_the_other_matches(self):
        for case, (start, end) in SEPARATE.items():
            if end is not None:
                with self.subTest(case):
                    self.assertEqual(list(Match.objects.overlapping_range(start, end)), [])

    def test_finds_a_match_without_end(self):
        self.match.end = None
        self.match.save()
        self.assertEqual(list(Match.objects.overlapping_range(at(20), at(22))), [self.match])


class SupervisorOverlapTests(MatchTestCase):
    """Carlo supervises Roma - Lazio. The rule is in clean(), not in the database."""

    def setUp(self):
        super().setUp()
        self.carlo = create_user("carlo")
        self.supervision = MatchSupervisors.objects.create(_match=self.match, supervisor=self.carlo)

    def supervise_another_match(self, supervisor, start, end):
        match = create_match(at_home=self.milan, against=self.inter, start=start, end=end)
        try:
            MatchSupervisors(_match=match, supervisor=supervisor).full_clean()
        finally:
            match.delete()

    def test_cannot_supervise_two_matches_at_the_same_time(self):
        for case, (start, end) in OVERLAPPING.items():
            with self.subTest(case), self.assertRaisesMessage(ValidationError, "already supervise"):
                self.supervise_another_match(self.carlo, start, end)

    def test_can_supervise_matches_at_different_times(self):
        for case, (start, end) in SEPARATE.items():
            with self.subTest(case):
                self.supervise_another_match(self.carlo, start, end)

    def test_another_supervisor_is_free(self):
        self.supervise_another_match(create_user("anna"), at(15), at(17))

    def test_supervision_does_not_overlap_itself(self):
        self.supervision.full_clean()

    def test_saved_supervision_cannot_move_to_an_overlapping_match(self):
        later = create_match(at_home=self.milan, against=self.inter, start=at(20), end=at(22))
        supervision = MatchSupervisors.objects.create(_match=later, supervisor=self.carlo)
        supervision._match = create_match(
            at_home=self.milan, against=self.inter, start=at(16), end=at(18)
        )
        with self.assertRaisesMessage(ValidationError, "already supervise"):
            supervision.full_clean()


class MatchTimezoneTests(MatchTestCase):
    """22:30 UTC of 10 May is already 11 May in Rome, but still 10 May in New York."""

    def late_match(self, timezone_name):
        return create_match(
            at_home=self.roma, against=self.lazio, timezone=timezone_name,
            start=datetime(2026, 5, 10, 22, 30, tzinfo=timezone.utc),
            end=datetime(2026, 5, 11, 0, 30, tzinfo=timezone.utc),
        )

    def call_up(self, match):
        """Paolo plays for Roma from 11 May."""
        paolo = create_user("paolo")
        TeamPlayerHistory.objects.create(player=paolo, team=self.roma, start=date(2026, 5, 11))
        CalledUpPlayer(_match=match, player=paolo, entry_minute=0, exit_minute=90).full_clean()

    def test_local_date_depends_on_the_place(self):
        self.assertEqual(self.late_match(ROME).local_date(), date(2026, 5, 11))
        Match.objects.all().delete()
        self.assertEqual(self.late_match(NEW_YORK).local_date(), date(2026, 5, 10))

    def test_player_registered_on_the_local_day_can_be_called_up(self):
        self.call_up(self.late_match(ROME))

    def test_player_not_yet_registered_on_the_local_day_cannot_be_called_up(self):
        with self.assertRaisesMessage(ValidationError, "not in a team"):
            self.call_up(self.late_match(NEW_YORK))

    def test_invalid_timezones_are_rejected(self):
        for name in ("", "+02:00", "Europe/Atlantis"):
            with self.subTest(name), self.assertRaises(ValidationError) as error:
                new_match(
                    at_home=self.milan, against=self.inter, start=at(15), timezone=name
                ).full_clean()
            self.assertEqual(list(error.exception.message_dict), ["timezone"])


class CalledUpPlayerTests(MatchTestCase):
    """Paolo plays for Roma and is called up for Roma - Lazio, for the whole match."""

    model = CalledUpPlayer

    def setUp(self):
        super().setUp()
        self.paolo = self.create_player("paolo", self.roma)
        self.called_up = self.call_up(self.paolo)

    def create_player(self, username, team):
        player = create_user(username)
        TeamPlayerHistory.objects.create(player=player, team=team, start=date(2024, 1, 1))
        return player

    def call_up(self, player):
        called_up = CalledUpPlayer(
            _match=self.match, player=player, entry_minute=0, exit_minute=90
        )
        called_up.full_clean()
        called_up.save()
        return called_up

    # --- rejected ------------------------------------------------------------

    def test_player_of_another_team_cannot_be_called_up(self):
        with self.assertRaisesMessage(ValidationError, "not in a team"):
            self.call_up(self.create_player("marco", self.napoli))

    def test_player_without_team_cannot_be_called_up(self):
        with self.assertRaisesMessage(ValidationError, "not in a team"):
            self.call_up(create_user("marco"))

    def test_player_cannot_be_called_up_twice_for_a_match(self):
        self.assertRejected(
            "violates unique constraint",
            _match=self.match, player=self.paolo, entry_minute=0, exit_minute=90,
        )

    def test_player_cannot_exit_before_entering(self):
        self.assertRejected(
            "violates check constraint",
            _match=self.match, player=create_user("marco"), entry_minute=80, exit_minute=10,
        )

    def test_entry_minute_cannot_be_negative(self):
        self.assertRejected(
            "violates check constraint",
            _match=self.match, player=create_user("marco"), entry_minute=-5, exit_minute=90,
        )

    # --- accepted ------------------------------------------------------------

    def test_players_of_both_teams_can_be_called_up(self):
        self.call_up(self.create_player("marco", self.lazio))

    def test_goals_and_assists_are_counted_per_player(self):
        marco = self.call_up(self.create_player("marco", self.lazio))
        for minute in (10, 20):
            CalledUpGoal.objects.create(called_up_player=self.called_up, minute=minute)
        CalledUpAssist.objects.create(called_up_player=self.called_up, minute=30)
        CalledUpGoal.objects.create(called_up_player=marco, minute=40)

        self.assertEqual((self.called_up.goals(), self.called_up.assists()), (2, 1))
        self.assertEqual((marco.goals(), marco.assists()), (1, 0))

    # --- deletion ------------------------------------------------------------

    def test_match_history_protects_teams_and_players(self):
        for protected in (self.roma, self.paolo):
            with self.subTest(str(protected)), self.assertRaises(RestrictedError):
                protected.delete()
