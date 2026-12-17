from django.contrib import admin

from .models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("recipient", "content_type", "event", "created_at", "read_at")
    list_filter = ("content_type", "read_at")
    search_fields = ("recipient__username",)
    autocomplete_fields = ("recipient",)
    list_select_related = ("recipient", "content_type")
    date_hierarchy = "created_at"
