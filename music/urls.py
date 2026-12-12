from django.conf import settings
from django.conf.urls.static import static
from django.urls import path, re_path
from . import views
from . import edit_views
from .metadata import analyze_bpm, metadata_sync
from .views import analyze_mp3, upload_mp3

app_name = 'music'
urlpatterns = [
    path('', views.MusicHomeView, name='music'),
    re_path(r'^music-detail/(?P<id>\d+)$', views.MusicDeView, name='music-detail'),
    path('music-detail/<int:id>/download/', views.download_music, name='download-music'),
    path('music-detail/<int:id>/edit/', edit_views.editor, name='audio-editor'),
    path('music-detail/<int:id>/edit/source/', edit_views.source_audio, name='audio-edit-source'),
    path('music-detail/<int:id>/edit/render/', edit_views.render_edit, name='audio-edit-render'),
    path('music-detail/<int:id>/edit/visibility/', edit_views.playlist_visibility, name='audio-playlist-visibility'),
    path('music-detail/<int:id>/edit/<uuid:edit_id>/download/', edit_views.download_edit, name='audio-edit-download'),
    path('music-detail/<int:id>/edit/<uuid:edit_id>/', edit_views.edit_status, name='audio-edit-status'),
    path('music-detail/<int:id>/edit/<uuid:edit_id>/preview/', edit_views.preview_audio, name='audio-edit-preview'),
    path('music-detail/<int:id>/edit/<uuid:edit_id>/publish/', edit_views.publish_edit, name='audio-edit-publish'),
    path('contact/', views.contact, name='contact'),
    path('videos/', views.video_list, name='video_list'),
    path('upload/', upload_mp3, name='upload-mp3'),
    path('analyze/<int:mp3_id>/', analyze_mp3, name='analyze-mp3'),
    path('metadata/<int:pk>/sync/', metadata_sync, name='metadata-sync'),
    path('metadata/<int:pk>/analyze-bpm/', analyze_bpm, name='analyze-bpm'),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
