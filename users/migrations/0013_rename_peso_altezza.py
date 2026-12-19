from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0012_teamtrainerhistory_teamtrainerhistory_same_team_no_overlap'),
    ]

    operations = [
        migrations.RenameField(model_name='user', old_name='peso', new_name='weight'),
        migrations.RenameField(model_name='user', old_name='altezza', new_name='height'),
    ]
