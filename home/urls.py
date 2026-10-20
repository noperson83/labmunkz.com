from django.urls import path
from .quvoretro_review import clock_review
from django.views.generic import TemplateView
from django.conf import settings
from django.conf.urls.static import static
from . import views
from .views import contactView, successView

app_name = 'home'
urlpatterns = [
    path('', views.index, name='home'),
    path('BPMMunkzPulse', views.bpmmunkz_pulse, name='bpmmunkz_pulse'),
    path('BPMMunkzPulse/', views.bpmmunkz_pulse, name='bpmmunkz_pulse_slash'),
    path('BPMMunkzPulse/privacy', views.bpmmunkz_pulse_privacy, name='bpmmunkz_pulse_privacy'),
    path('BPMMunkzPulse/privacy/', views.bpmmunkz_pulse_privacy, name='bpmmunkz_pulse_privacy_slash'),
    path('MunkzFidgetToy/privacy', views.munkz_fidget_toy_privacy, name='munkz_fidget_toy_privacy'),
    path('MunkzFidgetToy/privacy/', views.munkz_fidget_toy_privacy, name='munkz_fidget_toy_privacy_slash'),
    path('MunkzFidgetToy', views.munkz_fidget_toy, name='munkz_fidget_toy'),
    path('MunkzFidgetToy/', views.munkz_fidget_toy, name='munkz_fidget_toy_slash'),
    path('QuvoRetro', views.quvoretro, name='quvoretro'),
    path('QuvoRetro/', views.quvoretro, name='quvoretro_slash'),
    path('QuvoRetro/reviewer/clock/', clock_review, name='quvoretro_clock_review'),
    path('QuvoRetro/reviewer/clock/files/<str:filename>', clock_review, name='quvoretro_clock_review_file'),
    path('QuvoRetro/test/', TemplateView.as_view(template_name='home/quvoretro_tester_invitation.html'), name='quvoretro_tester_invitation'),
    path('QuvoRetro/privacy', views.quvoretro_privacy, name='quvoretro_privacy'),
    path('QuvoRetro/privacy/', views.quvoretro_privacy, name='quvoretro_privacy_slash'),
    path('subscribe/', views.subscribe, name='subscribe'),
    path('contact/', contactView, name='contact'),
    path('success/', successView, name='success'),
    path('send-newsletter/', views.send_newsletter, name='send_newsletter'),
    path('unsubscribe/<str:email>/', views.unsubscribe, name='unsubscribe'),
    path('secret-lab/', views.easter_egg, name='easter_egg'),

]
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
