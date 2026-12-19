from django.db import models
from django.utils.translation import gettext_lazy as _

class TipoAllenatoreChoices(models.TextChoices):
    HEAD = "head", _("head coach")
    ASSISTANT = "assistant", _("assistant coach")
    GOALKEEPER = "goalkeeper", _("goalkeeping coach")
    FITNESS = "fitness", _("fitness coach")