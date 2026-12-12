from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('music', '0011_audioedit')]
    operations = [
        migrations.AddField(model_name='audiofile', name='is_playlist_hidden',
            field=models.BooleanField(default=False, db_index=True, verbose_name='Hide from playlists')),
        migrations.AddField(model_name='audioedit', name='filename', field=models.CharField(max_length=120, blank=True)),
    ]
