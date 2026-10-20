from django.conf import settings
from django.conf.urls.static import static
from django.urls import path, re_path
from . import views
from .metadata import analyze_bpm, metadata_sync
from .views import analyze_mp3, upload_mp3

app_name = 'music'
urlpatterns = [
    path('', views.MusicHomeView, name='music'),
    re_path(r'^music-detail/(?P<id>\d+)$', views.MusicDeView, name='music-detail'),
    path('music-detail/<int:id>/download/', views.download_music, name='download-music'),
    path('contact/', views.contact, name='contact'),
    path('videos/', views.video_list, name='video_list'),
    path('upload/', upload_mp3, name='upload-mp3'),
    path('analyze/<int:mp3_id>/', analyze_mp3, name='analyze-mp3'),
    path('metadata/<int:pk>/sync/', metadata_sync, name='metadata-sync'),
    path('metadata/<int:pk>/analyze-bpm/', analyze_bpm, name='analyze-bpm'),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
