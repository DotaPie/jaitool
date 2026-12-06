import django.core.validators
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0001_initial'),
    ]

    operations = [
        migrations.RemoveField(
            model_name='historicalsystemsettings',
            name='allow_faulty_in_assembly',
        ),
        migrations.RemoveField(
            model_name='historicalsystemsettings',
            name='allow_reserved_in_assembly',
        ),
        migrations.RemoveField(
            model_name='historicalsystemsettings',
            name='allow_retired_in_assembly',
        ),
        migrations.RemoveField(
            model_name='systemsettings',
            name='allow_faulty_in_assembly',
        ),
        migrations.RemoveField(
            model_name='systemsettings',
            name='allow_reserved_in_assembly',
        ),
        migrations.RemoveField(
            model_name='systemsettings',
            name='allow_retired_in_assembly',
        ),
        migrations.AlterField(
            model_name='historicalsystemsettings',
            name='cleanup_after_n',
            field=models.PositiveSmallIntegerField(default=30, validators=[django.core.validators.MinValueValidator(1), django.core.validators.MaxValueValidator(365)], verbose_name='purge after'),
        ),
        migrations.AlterField(
            model_name='systemsettings',
            name='cleanup_after_n',
            field=models.PositiveSmallIntegerField(default=30, validators=[django.core.validators.MinValueValidator(1), django.core.validators.MaxValueValidator(365)], verbose_name='purge after'),
        ),
        migrations.RenameField(
            model_name='historicalsystemsettings',
            old_name='cleanup_auto_enabled',
            new_name='purge_deleted',
        ),
        migrations.RenameField(
            model_name='systemsettings',
            old_name='cleanup_auto_enabled',
            new_name='purge_deleted',
        ),
        migrations.AlterField(
            model_name='historicalsystemsettings',
            name='purge_deleted',
            field=models.BooleanField(default=True, verbose_name='purge deleted items'),
        ),
        migrations.AlterField(
            model_name='systemsettings',
            name='purge_deleted',
            field=models.BooleanField(default=True, verbose_name='purge deleted items'),
        ),
    ]
