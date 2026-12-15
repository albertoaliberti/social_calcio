from django.contrib import admin

from .models import Assignment, Directorship, Registration, Team


# --- inlines -----------------------------------------------------------------

class RegistrationInline(admin.TabularInline):
    model = Registration
    autocomplete_fields = ("player",)
    extra = 0


class AssignmentInline(admin.TabularInline):
    model = Assignment
    autocomplete_fields = ("coach",)
    extra = 0


# --- admins ------------------------------------------------------------------

@admin.register(Team)
class TeamAdmin(admin.ModelAdmin):
    list_display = ("name", "club")
    list_filter = ("club",)
    search_fields = ("name", "club__name")
    autocomplete_fields = ("club",)
    list_select_related = ("club",)
    inlines = [RegistrationInline, AssignmentInline]


class PeriodAdmin(admin.ModelAdmin):
    date_hierarchy = "start_date"


@admin.register(Registration)
class RegistrationAdmin(PeriodAdmin):
    list_display = ("player", "team", "position", "start_date", "end_date")
    list_filter = ("position", "team")
    search_fields = ("player__username", "team__name")
    autocomplete_fields = ("player", "team")
    list_select_related = ("player", "team")


@admin.register(Assignment)
class AssignmentAdmin(PeriodAdmin):
    list_display = ("coach", "team", "coach_type", "start_date", "end_date")
    list_filter = ("coach_type", "team")
    search_fields = ("coach__username", "team__name")
    autocomplete_fields = ("coach", "team")
    list_select_related = ("coach", "team")


@admin.register(Directorship)
class DirectorshipAdmin(PeriodAdmin):
    list_display = ("executive", "club", "role", "start_date", "end_date")
    list_filter = ("role", "club")
    search_fields = ("executive__username", "club__name")
    autocomplete_fields = ("executive", "club")
    list_select_related = ("executive", "club")
