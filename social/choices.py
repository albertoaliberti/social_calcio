from django.db import models
from django.utils.translation import gettext_lazy as _

class PostVisibility(models.TextChoices):
    team = 'team', _('team')
    society = 'society', _('society')
    followers = 'followers', _('followers')
    everyone = 'everyone', _('everyone')