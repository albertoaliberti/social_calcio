from django.contrib import admin
from django.utils.translation import gettext_lazy as _

from .models import Match, MatchCoach, MatchPlayer


# --- inlines -----------------------------------------------------------------

class MatchCoachInline(admin.TabularInline):
    model = MatchCoach
    autocomplete_fields = ("coach",)
    extra = 0


class MatchPlayerInline(admin.TabularInline):
    model = MatchPlayer
    autocomplete_fields = ("player",)
    extra = 0


# --- admins ------------------------------------------------------------------

@admin.register(Match)
class MatchAdmin(admin.ModelAdmin):
    list_display = ("__str__", "kickoff", "score_display", "status_display")
    list_filter = ("home_team", "away_team")
    search_fields = ("home_team__name", "away_team__name")
    autocomplete_fields = ("home_team", "away_team")
    list_select_related = ("home_team", "away_team")
    date_hierarchy = "kickoff"
    inlines = [MatchCoachInline, MatchPlayerInline]

    @admin.display(description=_("score"))
    def score_display(self, obj):
        return f"{obj.home_score} - {obj.away_score}"

    @admin.display(description=_("status"))
    def status_display(self, obj):
        return obj.status.label


@admin.register(MatchCoach)
class MatchCoachAdmin(admin.ModelAdmin):
    list_display = ("coach", "match")
    search_fields = ("coach__username", "match__home_team__name", "match__away_team__name")
    autocomplete_fields = ("match", "coach")
    list_select_related = ("coach", "match__home_team", "match__away_team")


@admin.register(MatchPlayer)
class MatchPlayerAdmin(admin.ModelAdmin):
    list_display = ("player", "match", "minute_in", "minute_out", "goals", "assists")
    search_fields = ("player__username", "match__home_team__name", "match__away_team__name")
    autocomplete_fields = ("match", "player")
    list_select_related = ("player", "match__home_team", "match__away_team")
