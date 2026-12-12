import json
from datetime import timedelta
from pathlib import Path
import tempfile
from unittest.mock import patch
import wave

import numpy as np
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, Client, RequestFactory, override_settings
from django.urls import reverse
from django.utils import timezone
from .models import AudioFile, AudioEdit, Stem
from .audio_editing import (EditError, create_draft, digest, edited_filename, ffmpeg, media_path,
    private_path, private_root, probe, process_next, publish_draft, render_draft, validate_regions)


class AudioEditTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.temp = tempfile.TemporaryDirectory(dir='/var/tmp')
        cls.root = Path(cls.temp.name)
        cls.media = cls.root / 'media'
        cls.media.mkdir()
        cls.settings_override = override_settings(MEDIA_ROOT=str(cls.media), AUDIO_EDIT_ROOT=str(cls.root/'private'))
        cls.settings_override.enable()
        cls.fixture = cls.root / 'fixture.mp3'
        ffmpeg(['-f', 'lavfi', '-i', 'aevalsrc=0.3*sin(2*PI*(220+130*t)*t):s=44100:d=4',
                '-ac', '2', '-c:a', 'libmp3lame', '-b:a', '256k', cls.fixture])

    @classmethod
    def tearDownClass(cls):
        cls.settings_override.disable()
        cls.temp.cleanup()
        super().tearDownClass()

    def setUp(self):
        user_model = get_user_model()
        self.staff = user_model.objects.create_user(email='editor@example.test', password='test-only')
        self.staff.is_staff = self.staff.is_admin = self.staff.is_active = True
        self.staff.save()
        self.customer = user_model.objects.create_user(email='listener@example.test', password='test-only')
        self.customer.is_active = True
        self.customer.save()
        self.client.force_login(self.staff)
        self.song = AudioFile.objects.create(title='Synthetic test signal', artist='Test', up_date=timezone.now(),
                                            audio_file='signal.mp3', duration=4, bpm=100, analyzed=True)
        self.path = self.media / 'signal.mp3'
        self.path.unlink(missing_ok=True)
        self.path.write_bytes(self.fixture.read_bytes())
        self.original_hash = digest(self.path)
        self.region = {'start':1,'end':2,'effect':'mute','gain':0.6}

    def draft(self, effect='mute', upload=None):
        return create_draft(self.song, self.staff, [{**self.region,'effect':effect}], upload, self.song.audio_file.name)

    def decoded(self, path, name):
        wav = self.root / name
        ffmpeg(['-i',path,'-ar','44100','-ac','2','-c:a','pcm_s16le',wav])
        with wave.open(str(wav),'rb') as f:
            return np.frombuffer(f.readframes(f.getnframes()), dtype='<i2').reshape(-1,2).astype(float)/32768

    def test_region_validation(self):
        for regions in ([], [{'start':0,'end':float('nan'),'effect':'bleep'}],
            [{'start':-1,'end':1,'effect':'bleep'}], [{'start':0,'end':31,'effect':'bleep'}],
            [{'start':0,'end':1,'effect':'custom'}], [{'start':0,'end':1,'effect':'shell'}],
            [self.region,self.region], [{'start':0,'end':1,'effect':'bleep','gain':2}]):
            with self.subTest(regions=regions), self.assertRaises(EditError):
                validate_regions(regions,120)

    def test_path_traversal(self):
        for path in ('../escape', '/etc/passwd'):
            with self.assertRaises(EditError): private_path(path)
            with self.assertRaises(EditError): media_path(path)

    def test_private_storage_cannot_be_in_media(self):
        with override_settings(AUDIO_EDIT_ROOT=str(self.media/'private')):
            with self.assertRaises(EditError): private_root()

    def test_snapshot_preserves_original(self):
        job=self.draft()
        self.assertEqual(digest(private_path(job.source_path)),self.original_hash)
        self.assertEqual(digest(self.path),self.original_hash)
        self.assertFalse(private_path(job.source_path).is_relative_to(self.media))

    def test_changed_source_name(self):
        with self.assertRaises(EditError):
            create_draft(self.song,self.staff,[self.region],expected_name='other.mp3')

    def test_invalid_custom_file(self):
        with self.assertRaises(EditError):
            self.draft('custom',SimpleUploadedFile('bad.mp3',b'not audio'))
        self.assertEqual(digest(self.path),self.original_hash)

    def test_render_mute_is_silent_only_inside_selection(self):
        job=self.draft();render_draft(job)
        data=self.decoded(private_path(f'jobs/{job.pk}/preview.mp3'),'mute.wav')
        source=self.decoded(self.path,'source.wav')
        self.assertEqual(len(data),len(source))
        self.assertLess(np.max(np.abs(data[48000:84000])),0.003)
        self.assertGreater(np.sqrt(np.mean(data[5000:30000]**2)),0.1)
        self.assertEqual(digest(self.path),self.original_hash)
        self.assertEqual(job.status,'ready')

    def test_reverse_flips_selected_audio(self):
        job=self.draft('reverse');render_draft(job)
        data=self.decoded(private_path(f'jobs/{job.pk}/preview.mp3'),'reverse.wav')
        source=self.decoded(self.path,'source-reverse.wav')
        expected=source[44100:88200][::-1]*0.6
        self.assertGreater(np.corrcoef(data[44600:87700,0],expected[500:-500,0])[0,1],0.98)

    def test_all_masking_effects_render(self):
        for effect in ('bleep','low_bleep','noise'):
            with self.subTest(effect=effect):
                job=self.draft(effect);render_draft(job)
                self.assertAlmostEqual(job.duration,4,places=2)
                self.assertEqual(job.status,'ready')

    def test_custom_sound_is_validated_and_looped(self):
        sample=self.root/'sound.wav'
        ffmpeg(['-f','lavfi','-i','sine=frequency=700:duration=0.1',sample])
        job=self.draft('custom',SimpleUploadedFile('tone.wav',sample.read_bytes()))
        render_draft(job)
        data=self.decoded(private_path(f'jobs/{job.pk}/preview.mp3'),'custom.wav')
        self.assertGreater(np.sqrt(np.mean(data[50000:80000]**2)),0.02)

    def test_publish_replaces_playlist_download_and_old_url(self):
        job=self.draft();render_draft(job);job.status='publishing';job.save();publish_draft(job)
        self.song.refresh_from_db()
        self.assertNotEqual(self.song.audio_file.name,'signal.mp3')
        self.assertTrue(self.path.is_symlink())
        self.assertEqual(digest(self.path),job.output_hash)
        self.assertEqual(digest(private_path(job.source_path)),self.original_hash)
        self.assertEqual(self.song.bpm,100)
        self.client.force_login(self.customer)
        response=self.client.get(reverse('music:download-music',args=[self.song.pk]))
        content=b''.join(response.streaming_content)
        self.assertEqual(content,private_path(f'jobs/{job.pk}/preview.mp3').read_bytes())
        page=self.client.get(reverse('music:music'))
        self.assertContains(page,self.song.audio_file.url)

    def test_second_publish_updates_every_old_alias(self):
        first=self.draft();render_draft(first);publish_draft(first);self.song.refresh_from_db()
        first_path=media_path(self.song.audio_file.name)
        second=self.draft('bleep');render_draft(second);publish_draft(second)
        self.assertEqual(digest(self.path),second.output_hash)
        self.assertEqual(digest(first_path),second.output_hash)
        self.assertEqual(digest(private_path(first.source_path)),self.original_hash)

    def test_publication_rolls_forward_after_database_interruption(self):
        job=self.draft();render_draft(job)
        with patch.object(AudioFile,'save',side_effect=RuntimeError('interruption')):
            with self.assertRaises(RuntimeError):publish_draft(job)
        self.assertTrue(self.path.is_symlink())
        job.refresh_from_db();publish_draft(job);self.song.refresh_from_db()
        self.assertEqual(digest(media_path(self.song.audio_file.name)),job.output_hash)

    def test_stale_preview_cannot_overwrite_changed_audio(self):
        job=self.draft();render_draft(job)
        with self.path.open('ab') as f:f.write(b'new metadata')
        changed=digest(self.path)
        with self.assertRaises(EditError):publish_draft(job)
        self.assertEqual(digest(self.path),changed)

    def test_shared_file_prevents_publication(self):
        job=self.draft();render_draft(job)
        AudioFile.objects.create(title='Other',audio_file='signal.mp3',up_date='2026-11-08')
        with self.assertRaises(EditError):publish_draft(job)

    def test_stems_prevent_accidental_exposure(self):
        job=self.draft();render_draft(job)
        Stem.objects.create(audio=self.song,audio_file='vocals.mp3')
        with self.assertRaises(EditError):publish_draft(job)

    def test_permissions_and_csrf(self):
        page=reverse('music:audio-editor',args=[self.song.pk])
        self.client.logout();self.assertEqual(self.client.get(page).status_code,302)
        self.client.force_login(self.customer);self.assertEqual(self.client.get(page).status_code,200)
        self.customer.is_staff=True;self.customer.save();self.assertEqual(self.client.get(page).status_code,200)
        csrf=Client(enforce_csrf_checks=True);csrf.force_login(self.staff)
        response=csrf.post(reverse('music:audio-edit-render',args=[self.song.pk]),{'regions':json.dumps([self.region])})
        self.assertEqual(response.status_code,403)

    def test_preview_private_and_publish_requires_confirmation(self):
        job=self.draft();render_draft(job)
        preview=reverse('music:audio-edit-preview',args=[self.song.pk,job.pk])
        response=self.client.get(preview)
        self.assertIn('no-store',response['Cache-Control']);response.close()
        self.assertEqual(self.client.post(reverse('music:audio-edit-publish',args=[self.song.pk,job.pk])).status_code,400)
        self.client.force_login(self.customer);self.assertEqual(self.client.get(preview).status_code,404)

    def test_queue_and_publish_api(self):
        response=self.client.post(reverse('music:audio-edit-render',args=[self.song.pk]),
                                 {'regions':json.dumps([self.region]),'source_name':self.song.audio_file.name})
        self.assertEqual(response.status_code,202)
        job=AudioEdit.objects.get(pk=response.json()['id'])
        self.assertTrue(process_next());job.refresh_from_db();self.assertEqual(job.status,'ready')
        response=self.client.post(reverse('music:audio-edit-publish',args=[self.song.pk,job.pk]),{'confirm':'publish'})
        self.assertEqual(response.status_code,202)
        self.assertTrue(process_next());job.refresh_from_db();self.assertEqual(job.status,'published')

    def test_render_failure_does_not_change_public_song(self):
        job=self.draft()
        with patch('music.audio_editing.render_draft',side_effect=EditError('Timeout')):
            process_next()
        job.refresh_from_db();self.assertEqual(job.status,'failed')
        self.assertEqual(digest(self.path),self.original_hash)

    def test_private_source_supports_bounded_and_suffix_ranges(self):
        url=reverse('music:audio-edit-source',args=[self.song.pk])
        original=self.path.read_bytes()
        for value,expected in [('bytes=10-29',original[10:30]),('bytes=-15',original[-15:])]:
            response=self.client.get(url,HTTP_RANGE=value)
            self.assertEqual(response.status_code,206)
            self.assertEqual(b''.join(response.streaming_content),expected)
            self.assertIn('no-store',response['Cache-Control'])
        for value in ['bytes=999999999-','bytes=2-1','bytes=0-1,4-9','bytes=-0']:
            self.assertEqual(self.client.get(url,HTTP_RANGE=value).status_code,416)

    def test_container_padding_at_last_word_is_trimmed(self):
        with patch('music.audio_editing.probe',return_value=4.05):
            job=create_draft(self.song,self.staff,[{'start':3,'end':4.02,'effect':'mute'}],expected_name='signal.mp3')
        render_draft(job)
        self.assertAlmostEqual(job.duration,4,places=2)

    def test_member_can_edit_and_download_only_their_own_version(self):
        self.client.force_login(self.customer)
        response=self.client.post(reverse('music:audio-edit-render',args=[self.song.pk]),
            {'regions':json.dumps([self.region]),'source_name':self.song.audio_file.name})
        self.assertEqual(response.status_code,202)
        job=AudioEdit.objects.get(pk=response.json()['id']);process_next();job.refresh_from_db()
        download=reverse('music:audio-edit-download',args=[self.song.pk,job.pk])
        response=self.client.get(download)
        self.assertEqual(response.status_code,200)
        self.assertIn('Synthetic_test_signal - Edited.mp3',response['Content-Disposition'])
        self.assertEqual(b''.join(response.streaming_content),private_path(f'jobs/{job.pk}/preview.mp3').read_bytes())
        self.assertEqual(self.client.post(reverse('music:audio-edit-publish',args=[self.song.pk,job.pk]),{'confirm':'publish'}).status_code,403)
        self.assertEqual(digest(self.path),self.original_hash)
        other=get_user_model().objects.create_user(email='other@example.test',password='test-only')
        other.is_active=True;other.save();self.client.force_login(other)
        for name in ['audio-edit-status','audio-edit-preview','audio-edit-download','audio-edit-publish']:
            url=reverse('music:'+name,args=[self.song.pk,job.pk])
            response=self.client.post(url,{'confirm':'publish'}) if name.endswith('publish') else self.client.get(url)
            self.assertEqual(response.status_code,404)
        self.assertNotContains(self.client.get(reverse('music:audio-editor',args=[self.song.pk])),str(job.pk))

    def test_uploader_can_publish_without_changing_display_metadata(self):
        self.song.munk=self.customer;self.song.save(update_fields=['munk'])
        before=(self.song.title,self.song.artist,self.song.album,self.song.group_album_id)
        job=create_draft(self.song,self.customer,[self.region],expected_name=self.song.audio_file.name)
        render_draft(job)
        self.client.force_login(self.customer)
        self.assertEqual(self.client.post(reverse('music:audio-edit-publish',args=[self.song.pk,job.pk]),{'confirm':'publish'}).status_code,202)
        process_next();self.song.refresh_from_db()
        self.assertEqual((self.song.title,self.song.artist,self.song.album,self.song.group_album_id),before)
        self.assertEqual(Path(self.song.audio_file.name).name,'Synthetic_test_signal - Edited.mp3')
        self.assertEqual(digest(self.path),digest(media_path(self.song.audio_file.name)))

    def test_visibility_owner_admin_only_and_reversible(self):
        url=reverse('music:audio-playlist-visibility',args=[self.song.pk])
        self.client.force_login(self.customer)
        self.assertEqual(self.client.post(url,{'hidden':'true'}).status_code,403)
        self.song.munk=self.customer;self.song.save(update_fields=['munk'])
        self.assertEqual(self.client.post(url,{'hidden':'true'}).status_code,200)
        self.song.refresh_from_db();self.assertTrue(self.song.is_playlist_hidden)
        self.assertNotContains(self.client.get(reverse('music:music')),self.song.title)
        self.assertEqual(self.client.post(url,{'hidden':'false'}).status_code,200)
        self.assertContains(self.client.get(reverse('music:music')),self.song.title)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.post(url,{'hidden':'invalid'}).status_code,400)
        self.assertEqual(self.client.post(url,{'hidden':'true'}).status_code,200)

    def test_edited_filenames_are_safe_and_do_not_stack_tags(self):
        for title in ['../../Danger: title?.mp3','Name - Edited','a'*500,'???','Cafe / song']:
            self.song.title=title
            filename=edited_filename(self.song)
            self.assertTrue(filename.endswith(' - Edited.mp3'))
            self.assertNotIn('/',filename)
            self.assertEqual(filename.count(' - Edited'),1)
            self.assertLess(len(filename.encode('utf-8')),255)

    def test_hls_manifest_is_not_an_allowed_uploaded_sound(self):
        manifest=SimpleUploadedFile('not-really.mp3',b'#EXTM3U\n#EXT-X-TARGETDURATION:4\n#EXTINF:4,\nfile:///etc/passwd\n#EXT-X-ENDLIST\n')
        with self.assertRaises(EditError):self.draft('custom',manifest)

    def test_member_daily_limit(self):
        for _ in range(10):
            AudioEdit.objects.create(audio=self.song,created_by=self.customer,source_name='signal.mp3',
                source_hash='0'*64,source_path='unused',status='failed')
        with self.assertRaisesRegex(EditError,'daily preview limit'):
            create_draft(self.song,self.customer,[self.region],expected_name='signal.mp3')

    def test_hidden_songs_are_excluded_from_album_home_and_artist_playlists(self):
        from group.models import Group, Album
        from group.views import AlbumDeView
        from home.views import index
        from munkz.views import ArtistProfileView
        group = Group.objects.create(group_name='Test group')
        album = Album.objects.create(pk=1, title='Test album', group=group,
            release_date='2026-11-08', total_tracks=1, duration=timedelta(seconds=4))
        self.song.group_album=album;self.song.save(update_fields=['group_album'])
        request = RequestFactory().get('/')
        request.user = self.customer
        self.customer.stage_name='Synthetic'
        self.customer.save(update_fields=['stage_name'])
        for hidden in (False, True):
            self.song.is_playlist_hidden=hidden;self.song.save(update_fields=['is_playlist_hidden'])
            with patch('group.views.render') as render:
                AlbumDeView(request, album.pk)
                self.assertEqual(list(render.call_args.kwargs['context']['album_song_list']), [] if hidden else [self.song])
            with patch('home.views.render') as render:
                index(request)
                self.assertEqual(list(render.call_args.kwargs['context']['doll_hair']), [] if hidden else [self.song])
            for artist_group in (None, group):
                self.customer.group=artist_group;self.customer.save(update_fields=['group'])
                with patch('munkz.views.render') as render:
                    ArtistProfileView(request, self.customer.pk)
                    context=render.call_args.kwargs['context']
                    self.assertEqual(list(context['tracks']), [] if hidden else [self.song])
                    self.assertEqual(list(context['featured_tracks']), [] if hidden else [self.song])

    def test_edited_mp3_preserves_embedded_song_tags(self):
        from mutagen.id3 import ID3, TIT2, TPE1, TALB
        tags=ID3(self.path)
        tags.add(TIT2(encoding=3,text=['Original title']))
        tags.add(TPE1(encoding=3,text=['Original artist']))
        tags.add(TALB(encoding=3,text=['Original album']))
        tags.save(self.path)
        job=self.draft();render_draft(job)
        edited=ID3(private_path(f'jobs/{job.pk}/preview.mp3'))
        for key in ('TIT2','TPE1','TALB'):
            self.assertEqual(edited[key].text,tags[key].text)
