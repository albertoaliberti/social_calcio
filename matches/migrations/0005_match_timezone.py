from django.db import migrations, models

import utils.validators


class Migration(migrations.Migration):

    dependencies = [
        ('matches', '0004_match_no_shared_team_overlap'),
    ]

    operations = [
        # No default on purpose: the timezone of an existing match cannot be guessed
        migrations.AddField(
            model_name='match',
            name='timezone',
            field=models.CharField(max_length=64, validators=[utils.validators.validate_timezone], verbose_name='timezone'),
        ),
    ]
