from django.conf import settings
from django.conf.urls.static import static
from django.urls import path, re_path
from . import views
from . import edit_views
from . import lyric_views
from . import helper_views
from .metadata import analyze_bpm, metadata_sync
from .views import analyze_mp3, upload_mp3

app_name = 'music'
urlpatterns = [
    path('helper/', helper_views.page, name='helper'),
    path('helper/pair/', helper_views.pairing, name='helper-pair'),
    path('helper/revoke/<uuid:device_id>/', helper_views.revoke, name='helper-revoke'),
    path('helper/api/connect/', helper_views.connect, name='helper-connect'),
    path('helper/api/claim/', helper_views.claim, name='helper-claim'),
    path('helper/api/offline/', helper_views.offline, name='helper-offline'),
    path('helper/api/jobs/<uuid:job_id>/ping/', helper_views.ping, name='helper-ping'),
    path('helper/api/jobs/<uuid:job_id>/input/<str:name>/', helper_views.source, name='helper-input'),
    path('helper/api/jobs/<uuid:job_id>/output/<str:name>/', helper_views.upload, name='helper-upload'),
    path('helper/api/jobs/<uuid:job_id>/finish/', helper_views.finish, name='helper-finish'),
    path('', views.MusicHomeView, name='music'),
    re_path(r'^music-detail/(?P<id>\d+)$', views.MusicDeView, name='music-detail'),
    path('music-detail/<int:id>/lyrics/', lyric_views.state, name='lyric-state'),
    path('music-detail/<int:id>/lyrics/save/', lyric_views.save, name='lyric-save'),
    path('music-detail/<int:id>/lyrics/publish/', lyric_views.publish, name='lyric-publish'),
    path('music-detail/<int:id>/lyrics/jobs/', lyric_views.create_job, name='lyric-job'),
    path('music-detail/<int:id>/lyrics/cancel/<uuid:job_id>/', lyric_views.cancel_job, name='lyric-cancel'),
    path('music-detail/<int:id>/lyrics/generated/<uuid:job_id>/', lyric_views.generated, name='lyric-generated'),
    path('music-detail/<int:id>/lyrics/video/<uuid:job_id>/', lyric_views.video, name='lyric-video'),
    path('music-detail/<int:id>/lyrics/export/<str:kind>/', lyric_views.export, name='lyric-export'),
    path('music-detail/<int:id>/lyrics/vocals/', lyric_views.vocal_preview, name='lyric-vocals'),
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
