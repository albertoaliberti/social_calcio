from django.contrib import admin

from .models import Comment, CommentLike, Follow, Media, Post, PostLike


# --- inlines -----------------------------------------------------------------

class PostMediaInline(admin.TabularInline):
    model = Media
    fk_name = "post"
    fields = ("file",)
    extra = 0


class CommentMediaInline(admin.TabularInline):
    model = Media
    fk_name = "comment"
    fields = ("file",)
    extra = 0


class CommentInline(admin.TabularInline):
    model = Comment
    autocomplete_fields = ("author",)
    extra = 0


class PostLikeInline(admin.TabularInline):
    model = PostLike
    autocomplete_fields = ("user",)
    extra = 0


class CommentLikeInline(admin.TabularInline):
    model = CommentLike
    autocomplete_fields = ("user",)
    extra = 0


# --- admins ------------------------------------------------------------------

@admin.register(Post)
class PostAdmin(admin.ModelAdmin):
    list_display = ("__str__", "author", "visibility", "match", "created_at")
    list_filter = ("visibility",)
    search_fields = ("text", "author__username")
    autocomplete_fields = ("author", "match")
    list_select_related = ("author", "match__home_team", "match__away_team")
    date_hierarchy = "created_at"
    inlines = [PostMediaInline, CommentInline, PostLikeInline]


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    list_display = ("__str__", "author", "post", "created_at")
    search_fields = ("text", "author__username")
    autocomplete_fields = ("post", "author")
    list_select_related = ("author", "post__author")
    date_hierarchy = "created_at"
    inlines = [CommentMediaInline, CommentLikeInline]


@admin.register(Media)
class MediaAdmin(admin.ModelAdmin):
    list_display = ("__str__", "post", "comment")
    autocomplete_fields = ("post", "comment")
    list_select_related = ("post__author", "comment__author")


@admin.register(PostLike)
class PostLikeAdmin(admin.ModelAdmin):
    list_display = ("user", "post", "created_at")
    search_fields = ("user__username",)
    autocomplete_fields = ("user", "post")
    list_select_related = ("user", "post__author")


@admin.register(CommentLike)
class CommentLikeAdmin(admin.ModelAdmin):
    list_display = ("user", "comment", "created_at")
    search_fields = ("user__username",)
    autocomplete_fields = ("user", "comment")
    list_select_related = ("user", "comment__author")


@admin.register(Follow)
class FollowAdmin(admin.ModelAdmin):
    list_display = ("follower", "followed", "created_at")
    search_fields = ("follower__username", "followed__username")
    autocomplete_fields = ("follower", "followed")
    list_select_related = ("follower", "followed")
