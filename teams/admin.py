from django.contrib import admin

from .models import Assignment, Directorship, Registration, Team


# --- inlines -----------------------------------------------------------------

class PeriodInline(admin.TabularInline):
    extra = 0


class RegistrationInline(PeriodInline):
    model = Registration
    autocomplete_fields = ("player",)


class AssignmentInline(PeriodInline):
    model = Assignment
    autocomplete_fields = ("coach",)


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
    list_display = ("player", "team", "start_date", "end_date")
    list_filter = ("team",)
    search_fields = ("player__user__username", "team__name")
    autocomplete_fields = ("player", "team")
    list_select_related = ("player__user", "team")


@admin.register(Assignment)
class AssignmentAdmin(PeriodAdmin):
    list_display = ("coach", "team", "start_date", "end_date")
    list_filter = ("team",)
    search_fields = ("coach__user__username", "team__name")
    autocomplete_fields = ("coach", "team")
    list_select_related = ("coach__user", "team")


@admin.register(Directorship)
class DirectorshipAdmin(PeriodAdmin):
    list_display = ("executive", "club", "role", "start_date", "end_date")
    list_filter = ("role", "club")
    search_fields = ("executive__user__username", "club__name")
    autocomplete_fields = ("executive", "club")
    list_select_related = ("executive__user", "club")
