from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.utils.translation import gettext_lazy as _

from teams.models import Assignment, Directorship, Registration

from .models import Club, User


# --- inlines: the user's club account and history ----------------------------

class ClubInline(admin.TabularInline):
    model = Club
    can_delete = False
    extra = 0


class RegistrationInline(admin.TabularInline):
    model = Registration
    autocomplete_fields = ("team",)
    extra = 0


class AssignmentInline(admin.TabularInline):
    model = Assignment
    autocomplete_fields = ("team",)
    extra = 0


class DirectorshipInline(admin.TabularInline):
    model = Directorship
    autocomplete_fields = ("club",)
    extra = 0


# --- admins ------------------------------------------------------------------

@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("username", "email", "first_name", "last_name", "roles_display", "is_staff")
    list_filter = ("is_staff", "is_superuser", "is_active", "gender")
    autocomplete_fields = ("parent",)
    inlines = [ClubInline, RegistrationInline, AssignmentInline, DirectorshipInline]

    fieldsets = (
        (None, {"fields": ("username", "password")}),
        (
            _("Personal info"),
            {"fields": ("first_name", "last_name", "email", "birth_date", "gender")},
        ),
        (_("Body data"), {"fields": ("weight", "height")}),
        (_("Parent authorization"), {"fields": ("parent", "parent_authorization_date")}),
        (
            _("Notification preferences"),
            {
                "fields": (
                    "notify_post_likes",
                    "notify_comment_likes",
                    "notify_comments",
                    "notify_follows",
                    "notify_posts",
                    "notify_matches",
                )
            },
        ),
        (
            _("Permissions"),
            {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")},
        ),
        (_("Important dates"), {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "username",
                    "email",
                    "first_name",
                    "last_name",
                    "birth_date",
                    "gender",
                    "password1",
                    "password2",
                ),
            },
        ),
    )

    @admin.display(description=_("roles"))
    def roles_display(self, obj):
        return ", ".join(str(role) for role in obj.roles) or _("guest")


@admin.register(Club)
class ClubAdmin(admin.ModelAdmin):
    list_display = ("name", "vat_number", "user")
    search_fields = ("name", "vat_number", "user__username")
    autocomplete_fields = ("user",)
    list_select_related = ("user",)
