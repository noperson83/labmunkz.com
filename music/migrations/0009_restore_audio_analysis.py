from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('music', '0008_auto_20251117_2254')]

    operations = [
        migrations.AddField(
            model_name='audiofile', name='bpm',
            field=models.FloatField(blank=True, help_text='Detected beats per minute', null=True),
        ),
        migrations.AddField(
            model_name='audiofile', name='bpm2',
            field=models.CharField(default='Unknown BPM', help_text='Displayed BPM', max_length=255),
        ),
        migrations.AddField(
            model_name='audiofile', name='analyzed',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='audiofile', name='duration',
            field=models.FloatField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='audiofile', name='key',
            field=models.CharField(blank=True, max_length=10, null=True),
        ),
        migrations.AddField(
            model_name='audiofile', name='rms_data',
            field=models.JSONField(blank=True, null=True),
        ),
    ]
