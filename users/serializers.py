from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from core.api import ModelValidationMixin

PROFILE_FIELDS = ["first_name", "last_name", "birth_date", "gender", "weight", "height"]


class RegisterSerializer(ModelValidationMixin, serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, style={"input_type": "password"})

    class Meta:
        model = get_user_model()
        fields = ["id", "username", "email", "password", *PROFILE_FIELDS]

    def validate(self, attrs):
        attrs = super().validate(attrs)
        # Built from the data, so the validators can compare password and username, email...
        user = self.Meta.model(**{name: value for name, value in attrs.items() if name != "password"})
        try:
            validate_password(attrs["password"], user)
        except DjangoValidationError as error:
            raise serializers.ValidationError({"password": error.messages})
        return attrs

    def create(self, validated_data):
        return self.Meta.model.objects.create_user(**validated_data)


class MeSerializer(ModelValidationMixin, serializers.ModelSerializer):
    """The logged-in user: profile, notification preferences and current roles."""

    # Model properties: declared so that the OpenAPI schema knows their type
    is_player = serializers.BooleanField(read_only=True)
    is_coach = serializers.BooleanField(read_only=True)
    is_executive = serializers.BooleanField(read_only=True)
    is_parent = serializers.BooleanField(read_only=True)
    is_club = serializers.BooleanField(read_only=True)
    roles = serializers.ListField(child=serializers.CharField(), read_only=True)

    class Meta:
        model = get_user_model()
        fields = [
            "id", "username", "email", *PROFILE_FIELDS,
            "notify_post_likes", "notify_comment_likes", "notify_comments",
            "notify_follows", "notify_posts", "notify_matches",
            # Booleans for the app's logic, translated labels for display
            "is_player", "is_coach", "is_executive", "is_parent", "is_club", "roles",
        ]
        read_only_fields = ["username"]


class LoginResponseSerializer(serializers.Serializer):
    """Only describes the login response in the OpenAPI schema."""

    token = serializers.CharField()
    expiry = serializers.DateTimeField()
    user = MeSerializer()
