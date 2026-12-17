"""Building blocks shared by the API views and serializers of every app."""
from copy import copy

from django.core.exceptions import NON_FIELD_ERRORS
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import serializers
from rest_framework.settings import api_settings


class ModelValidationMixin:
    """For ModelSerializers: run the model validation that DRF skips.

    DRF does not call ``full_clean()``, so ``clean()`` and the database
    constraints (e.g. overlapping periods) would surface as a 500 instead of a
    400. The current user must be part of the validated data
    (``HiddenField(default=CurrentUserDefault())``), not passed to ``save()``.
    """

    def validate(self, attrs):
        attrs = super().validate(attrs)  # pyright: ignore[reportAttributeAccessIssue]
        instance = copy(self.instance) if self.instance else self.Meta.model()  # pyright: ignore[reportAttributeAccessIssue]
        fields = {field.name for field in instance._meta.concrete_fields}
        for name, value in attrs.items():
            if name in fields:
                setattr(instance, name, value)
        try:
            instance.full_clean()
        except DjangoValidationError as error:
            errors = error.message_dict
            if NON_FIELD_ERRORS in errors:
                errors[api_settings.NON_FIELD_ERRORS_KEY] = errors.pop(NON_FIELD_ERRORS)  # pyright: ignore[reportArgumentType]
            raise serializers.ValidationError(errors)
        return attrs


class NotifyOnCreateMixin:
    """For views creating ``Notifiable`` events: notify once the event is committed."""

    def perform_create(self, serializer):
        super().perform_create(serializer)  # pyright: ignore[reportAttributeAccessIssue]
        transaction.on_commit(serializer.instance.notify)
