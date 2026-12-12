import hashlib
import json
from unittest.mock import patch
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from .tests_lyrics import LyricsTests, WORDS
from .lyrics import queue_job, worker_online
from .models import LyricDevice, LyricJob, LyricPairing, LyricSheet
from .audio_editing import private_path


class HelperTests(LyricsTests):
    def pair(self, user=None):
        browser = Client()
        browser.force_login(user or self.owner)
        response = browser.post(reverse('music:helper-pair'), json.dumps({'label': 'Test computer'}), content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        code = response.json()['code']
        native = Client(enforce_csrf_checks=True)
        response = native.post(reverse('music:helper-connect'), json.dumps({'code': code}), content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        native.defaults['HTTP_AUTHORIZATION'] = 'Bearer ' + data['token']
        return native, data, code

    def api(self, client, name, args=None, data=None):
        return client.post(reverse('music:'+name, args=args or []), json.dumps(data or {}), content_type='application/json')

    def claimed(self):
        self.saved()
        native, data, _ = self.pair()
        self.assertEqual(self.api(native, 'helper-claim').status_code, 200)
        job = queue_job(self.audio, self.owner, 'transcribe', 1)
        result = self.api(native, 'helper-claim').json()['job']
        native.defaults['HTTP_X_JOB_LEASE'] = result['lease']
        return native, data, job, result

    def test_codes_are_one_use_and_only_hashes_stored(self):
        native, data, code = self.pair()
        device = LyricDevice.objects.get(pk=data['device'])
        self.assertNotEqual(device.token_hash, data['token'])
        self.assertEqual(device.token_hash, hashlib.sha256(data['token'].encode()).hexdigest())
        self.assertFalse(LyricPairing.objects.exists())
        response = Client().post(reverse('music:helper-connect'), json.dumps({'code': code}), content_type='application/json')
        self.assertEqual(response.status_code, 401)
        self.assertEqual(self.api(native,'helper-claim').status_code, 200)
        self.assertTrue(worker_online(self.owner))
        self.assertFalse(worker_online(self.other))

    def test_pairing_csrf_and_invalid_code(self):
        browser=Client(enforce_csrf_checks=True)
        browser.force_login(self.owner)
        response=self.api(browser,'helper-pair',data={'label':'PC'})
        self.assertEqual(response.status_code,403)
        self.assertEqual(self.api(Client(),'helper-connect',data={'code':'wrong'}).status_code,401)
        self.assertEqual(self.api(Client(),'helper-claim').status_code,401)

    def test_expired_code_and_token(self):
        self.api(self.client,'helper-pair',data={'label':'PC'})
        LyricPairing.objects.update(expires_at=timezone.now()-timezone.timedelta(seconds=1))
        native,data,_=self.pair()
        LyricDevice.objects.filter(pk=data['device']).update(expires_at=timezone.now()-timezone.timedelta(seconds=1))
        self.assertEqual(self.api(native,'helper-claim').status_code,401)

    def test_cross_artist_and_cross_device_cannot_take_jobs(self):
        native,data,job,result=self.claimed()
        outsider,_,_=self.pair(self.other)
        self.assertIsNone(self.api(outsider,'helper-claim').json()['job'])
        outsider.defaults['HTTP_X_JOB_LEASE']=result['lease']
        self.assertEqual(outsider.get(result['inputs']['source']['url']).status_code,404)
        second,_,_=self.pair()
        second.defaults['HTTP_X_JOB_LEASE']=result['lease']
        self.assertEqual(second.get(result['inputs']['source']['url']).status_code,404)
        self.assertEqual(self.api(outsider,'helper-finish',[job.pk]).status_code,404)

    def test_disconnect_revokes_token_and_cancels_active_job(self):
        native,data,job,result=self.claimed()
        response=self.api(self.client,'helper-revoke',[data['device']])
        self.assertEqual(response.status_code,200)
        self.assertEqual(native.get(result['inputs']['source']['url']).status_code,401)
        self.assertEqual(self.api(native,'helper-ping',[job.pk]).status_code,401)
        job.refresh_from_db()
        self.assertEqual(job.status,'cancelled')

    def test_upload_validation_and_results_require_artist_review(self):
        native,data,job,result=self.claimed()
        downloaded=native.get(result['inputs']['source']['url'])
        self.assertEqual(b''.join(downloaded.streaming_content),self.source.read_bytes())
        words=[{'text':'Generated suggestion','start':.3,'end':1.2}]
        payloads={'words.json':json.dumps({'words':words}).encode(),'vocals.mp3':self.source.read_bytes(),'instrumental.mp3':self.source.read_bytes()}
        bad=native.post(reverse('music:helper-upload',args=[job.pk,'words.json']),b'invalid',content_type='application/octet-stream',HTTP_X_CONTENT_SHA256='0'*64)
        self.assertEqual(bad.status_code,409)
        self.assertFalse((private_path(f'lyrics/{job.pk}')/'words.json').exists())
        hashes={}
        for name,payload in payloads.items():
            hashes[name]=hashlib.sha256(payload).hexdigest()
            response=native.post(reverse('music:helper-upload',args=[job.pk,name]),payload,content_type='application/octet-stream',HTTP_X_CONTENT_SHA256=hashes[name])
            self.assertEqual(response.status_code,200,response.content)
        response=self.api(native,'helper-finish',[job.pk],{'hashes':hashes})
        self.assertEqual(response.status_code,200,response.content)
        sheet=LyricSheet.objects.get(audio=self.audio)
        self.assertEqual(sheet.words,WORDS)
        self.assertEqual(sheet.published_words,[])
        job.refresh_from_db()
        self.assertEqual(job.result_words,words)
        self.assertEqual(job.status,'ready')
        self.assertEqual(self.api(native,'helper-ping',[job.pk]).status_code,404)

    def test_token_cannot_save_or_publish(self):
        native,_,_=self.pair()
        response=native.post(self.base+'publish/',json.dumps({'revision':0,'publish':True}),content_type='application/json')
        self.assertIn(response.status_code,[302,403])
        self.assertFalse(LyricSheet.objects.exists())

    def test_ownership_change_blocks_download(self):
        native,_,job,result=self.claimed()
        self.audio.munk=self.other
        self.audio.save(update_fields=['munk'])
        self.assertEqual(native.get(result['inputs']['source']['url']).status_code,409)

    def test_artist_can_cancel_job(self):
        native,_,job,result=self.claimed()
        response=self.client.post(reverse('music:lyric-cancel',args=[self.audio.pk,job.pk]),'{}',content_type='application/json')
        self.assertEqual(response.status_code,200)
        self.assertEqual(self.api(native,'helper-ping',[job.pk]).status_code,404)
