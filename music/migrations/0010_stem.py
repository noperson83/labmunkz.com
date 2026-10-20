from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [('music', '0009_restore_audio_analysis')]

    operations = [
        migrations.CreateModel(
            name='Stem',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('stem_type', models.CharField(choices=[('vocals', 'Vocals'), ('drums', 'Drums'), ('bass', 'Bass'), ('music', 'Music'), ('other', 'Other')], default='other', max_length=20)),
                ('audio_file', models.FileField(upload_to='stems/')),
                ('volume', models.FloatField(default=1.0)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('audio', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='stems', to='music.audiofile')),
            ],
            options={'ordering': ['stem_type', 'id']},
        ),
    ]
