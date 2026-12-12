import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch
import uuid
from helper_client import API, APIClient, HelperError, Worker, file_hash, processing_python
from lyric_pipeline import ffmpeg_path


class ClientTests(unittest.TestCase):
    def test_windowless_python_uses_console_worker(self):
        with tempfile.TemporaryDirectory() as temporary:
            console = Path(temporary)/'python.exe'
            console.touch()
            with patch('helper_client.sys.executable', str(console.with_name('pythonw.exe'))):
                self.assertEqual(processing_python(), str(console))

    def test_external_urls_never_receive_token(self):
        session=Mock()
        client=APIClient('fictional-token',session)
        for url in ('https://evil.test/','//evil.test/','/music/helper/api/../admin/','/admin/'):
            with self.assertRaises(HelperError):client.request(url)
        session.request.assert_not_called()

    def test_redirects_are_not_followed(self):
        session=Mock()
        response=Mock(status_code=302)
        response.json.return_value={}
        session.request.return_value=response
        client=APIClient('fictional-token',session)
        with self.assertRaises(HelperError):client.request(API+'claim/')
        self.assertFalse(session.request.call_args.kwargs['allow_redirects'])

    def test_wrong_download_hash_fails(self):
        response=Mock()
        response.iter_content.return_value=[b'audio']
        with tempfile.TemporaryDirectory() as folder, patch.object(APIClient,'request',return_value=response):
            with self.assertRaises(HelperError):
                APIClient().download({'url':API+'job/input/source/','size':5,'sha256':'0'*64},Path(folder)/'audio.mp3','lease',threading.Event())

    def test_worker_renders_and_uploads_actual_mp4(self):
        with tempfile.TemporaryDirectory() as temporary:
            self.render_fixture(Path(temporary))

    def render_fixture(self, root):
        source=root/'synthetic.wav'
        subprocess.run([ffmpeg_path(), '-v', 'error', '-f', 'lavfi', '-i',
                        'sine=frequency=440:duration=3', str(source)], check=True)
        words=[{'text':'Lab Munkz', 'start':.2, 'end':1.4}, {'text':'Network', 'start':1.6, 'end':2.8}]
        job={'id':str(uuid.uuid4()),'lease':str(uuid.uuid4()),'kind':'teleprompter','language':'en','title':'Synthetic QA',
             'source_hash':file_hash(source),'words':words,'inputs':{'source':{'url':API+'test/source','sha256':file_hash(source),'size':source.stat().st_size}}}
        class LocalAPI:
            uploads=[]
            completed=False
            def download(self,item,destination,lease,cancel):shutil.copyfile(source,destination)
            def request(self,path,**kwargs):
                if 'file' in kwargs:
                    video=kwargs['file']
                    self.uploads.append((video.name,file_hash(video),video.stat().st_size))
                    shutil.copyfile(video,root/'worker-teleprompter.mp4')
                if path.endswith('/finish/') and kwargs.get('data',{}).get('hashes'):
                    self.completed=True
                return {'ok':True}
        api=LocalAPI()
        worker=Worker(api,lambda text:None)
        import sys
        executable = str(Path(sys.executable).with_name('pythonw.exe')) if sys.platform == 'win32' else sys.executable
        with patch('helper_client.sys.executable', executable):
            worker.process(job)
        self.assertTrue(api.completed)
        self.assertEqual(api.uploads[0][0],'render.mp4')
        self.assertGreater(api.uploads[0][2],10000)


if __name__=='__main__':unittest.main()
