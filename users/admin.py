from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.utils.translation import gettext_lazy as _

from .models import Club, Coach, Executive, Parent, Player, User


# --- inlines -----------------------------------------------------------------

class ProfileInline(admin.TabularInline):
    can_delete = False
    extra = 0


class PlayerInline(ProfileInline):
    model = Player
    fk_name = "user"  # Player also has a FK to Parent


class CoachInline(ProfileInline):
    model = Coach


class ParentInline(ProfileInline):
    model = Parent


class ExecutiveInline(ProfileInline):
    model = Executive


class ClubInline(ProfileInline):
    model = Club


class AuthorizedPlayerInline(admin.TabularInline):
    """Players authorized by a parent (PARENT_AUTHORIZES)."""

    model = Player
    fk_name = "parent"
    fields = ("user", "position", "authorization_date")
    autocomplete_fields = ("user",)
    extra = 0


# --- users -------------------------------------------------------------------

@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("username", "email", "first_name", "last_name", "roles_display", "is_staff")
    list_filter = ("is_staff", "is_superuser", "is_active", "gender")
    inlines = [PlayerInline, CoachInline, ParentInline, ExecutiveInline, ClubInline]

    fieldsets = (
        (None, {"fields": ("username", "password")}),
        (
            _("Personal info"),
            {"fields": ("first_name", "last_name", "email", "birth_date", "gender")},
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
        names = [str(role._meta.verbose_name) for role in obj.roles]
        return ", ".join(names) or _("guest")


# --- profiles ----------------------------------------------------------------

class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user",)
    search_fields = ("user__username", "user__email", "user__first_name", "user__last_name")
    autocomplete_fields = ("user",)
    list_select_related = ("user",)


@admin.register(Player)
class PlayerAdmin(ProfileAdmin):
    list_display = ("user", "position", "weight", "height", "parent")
    list_filter = ("position",)
    autocomplete_fields = ("user", "parent")


@admin.register(Coach)
class CoachAdmin(ProfileAdmin):
    list_display = ("user", "coach_type")
    list_filter = ("coach_type",)


@admin.register(Parent)
class ParentAdmin(ProfileAdmin):
    inlines = [AuthorizedPlayerInline]


@admin.register(Executive)
class ExecutiveAdmin(ProfileAdmin):
    pass


@admin.register(Club)
class ClubAdmin(ProfileAdmin):
    list_display = ("name", "vat_number", "user")
    search_fields = ("name", "vat_number", *ProfileAdmin.search_fields)
