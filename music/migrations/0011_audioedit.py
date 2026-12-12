import uuid
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [('music', '0010_stem'), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [migrations.CreateModel(name='AudioEdit', fields=[
        ('id', models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
        ('source_name', models.CharField(max_length=180)),
        ('source_hash', models.CharField(max_length=64)),
        ('source_path', models.CharField(max_length=240)),
        ('sample_path', models.CharField(max_length=240, blank=True)),
        ('regions', models.JSONField(default=list)),
        ('status', models.CharField(max_length=16, default='queued', choices=[(v, v.title()) for v in
            ('queued', 'rendering', 'ready', 'publishing', 'published', 'failed')])),
        ('output_hash', models.CharField(max_length=64, blank=True)),
        ('duration', models.FloatField(null=True)),
        ('waveform', models.JSONField(default=list)),
        ('error', models.CharField(max_length=300, blank=True)),
        ('created_at', models.DateTimeField(auto_now_add=True)),
        ('updated_at', models.DateTimeField(auto_now=True)),
        ('published_at', models.DateTimeField(null=True)),
        ('audio', models.ForeignKey(to='music.audiofile', related_name='edits', on_delete=django.db.models.deletion.PROTECT)),
        ('created_by', models.ForeignKey(to=settings.AUTH_USER_MODEL, null=True, on_delete=django.db.models.deletion.SET_NULL)),
    ], options={'ordering': ['-created_at']})]
