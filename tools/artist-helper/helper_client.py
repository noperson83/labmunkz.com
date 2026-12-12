"""HTTPS-only artist helper. No server shell, browser cookies, or arbitrary URLs."""
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import urlsplit
import uuid
import requests

SITE = 'https://labmunkz.com'
API = '/music/helper/api/'
MAX_FILE = 180 * 1024**2


class HelperError(Exception):
    pass


class APIClient:
    def __init__(self, token='', session=None):
        self.token = token
        self.session = session or requests.Session()

    def request(self, path, method='POST', *, data=None, file=None, lease=None, stream=False):
        if not isinstance(path, str) or not path.startswith(API) or '..' in path or '\\' in path or urlsplit(path).netloc:
            raise HelperError('Refusing an unexpected server URL.')
        headers = {'Accept': 'application/json', 'User-Agent': 'LabMunkzHelper/0.1.1'}
        if self.token:
            headers['Authorization'] = 'Bearer ' + self.token
        if lease:
            headers['X-Job-Lease'] = lease
        if file:
            headers.update({'Content-Type': 'application/octet-stream', 'Content-Length': str(file.stat().st_size),
                            'X-Content-SHA256': file_hash(file)})
        try:
            with file.open('rb') if file else empty_context() as handle:
                response = self.session.request(method, SITE + path, headers=headers, json=data if not file else None,
                    data=handle if file else None, timeout=(15, 120 if file else 60 if stream else 30), allow_redirects=False, stream=stream)
        except requests.RequestException as exc:
            raise HelperError('Could not reach Lab Munkz. Check your connection.') from exc
        if not 200 <= response.status_code < 300:
            try:
                message = response.json().get('error', 'Job stopped or permission changed.')
            except (ValueError, AttributeError):
                message = 'Job stopped or permission changed.'
            response.close()
            raise HelperError(message)
        return response if stream else response.json()

    def pair(self, code):
        result = self.request(API + 'connect/', data={'code': code.strip()})
        self.token = result['token']
        return result

    def download(self, item, destination, lease, cancelled):
        size = item['size']
        if not isinstance(size, int) or not 0 < size <= MAX_FILE:
            raise HelperError('Input is too large.')
        response = self.request(item['url'], 'GET', lease=lease, stream=True)
        checksum, total = hashlib.sha256(), 0
        try:
            with destination.open('xb') as output:
                for chunk in response.iter_content(65536):
                    if cancelled.is_set():
                        raise HelperError('Cancelled.')
                    total += len(chunk)
                    if total > size:
                        raise HelperError('Input size changed.')
                    checksum.update(chunk)
                    output.write(chunk)
        finally:
            response.close()
        if total != size or checksum.hexdigest() != item['sha256']:
            raise HelperError('Downloaded audio failed verification.')


class empty_context:
    def __enter__(self):
        return None

    def __exit__(self, *args):
        pass


def file_hash(path):
    with path.open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def processing_python():
    executable = Path(sys.executable)
    # pythonw can discard inherited streams in nested console workers on Windows.
    if executable.name.lower() == 'pythonw.exe':
        executable = executable.with_name('python.exe')
        if not executable.is_file():
            raise HelperError('The processing Python runtime is missing. Reopen the installer.')
    return str(executable)


def stop_process(process):
    if process.poll() is not None:
        return
    if os.name == 'nt':
        subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'], capture_output=True, timeout=20,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    else:
        os.killpg(process.pid, signal.SIGTERM)
    try:
        process.wait(timeout=15)
    except subprocess.TimeoutExpired:
        if os.name != 'nt':
            os.killpg(process.pid, signal.SIGKILL)
        process.wait(timeout=10)


class Worker:
    def __init__(self, api, notify, model='small'):
        self.api, self.notify, self.model = api, notify, model
        self.stop = threading.Event()
        self.cancel = threading.Event()

    def process(self, job):
        job_id, lease = str(uuid.UUID(job['id'])), str(uuid.UUID(job['lease']))
        if job['kind'] not in {'transcribe', 'karaoke', 'teleprompter'} or job['language'] not in {'en', 'es', 'auto'}:
            raise HelperError('Unknown job type.')
        endpoint = API + f'jobs/{job_id}/'
        heartbeat_stop = threading.Event()
        def beat():
            while not heartbeat_stop.wait(20):
                try:
                    self.api.request(endpoint + 'ping/', lease=lease, data={})
                except HelperError as exc:
                    self.notify(str(exc))
                    self.cancel.set()
                    break
        heartbeat = threading.Thread(target=beat, daemon=True)
        heartbeat.start()
        try:
            with tempfile.TemporaryDirectory(prefix='labmunkz-helper-') as temporary:
                folder = Path(temporary)
                inputs = {}
                self.notify('Downloading: ' + job.get('title', 'Song'))
                for name, item in job['inputs'].items():
                    if name not in {'source', 'vocals', 'instrumental', 'cover'}:
                        raise HelperError('Unexpected input.')
                    destination = folder / (name + ('.jpg' if name == 'cover' else '.mp3'))
                    self.api.download(item, destination, lease, self.cancel)
                    inputs[name] = destination
                if file_hash(inputs['source']) != job['source_hash']:
                    raise HelperError('Source verification failed.')
                output = folder / 'result'
                command = [processing_python(), str(Path(__file__).with_name('lyric_pipeline.py'))]
                if job['kind'] == 'transcribe':
                    command += ['transcribe', '--audio', str(inputs['source']), '--output', str(output),
                                '--model', self.model, '--device', 'cpu', '--language', job['language']]
                    if 'vocals' in inputs and 'instrumental' in inputs:
                        command += ['--vocals', str(inputs['vocals']), '--instrumental', str(inputs['instrumental'])]
                    names = ['words.json', 'vocals.mp3', 'instrumental.mp3']
                else:
                    output.mkdir()
                    words = folder / 'words.json'
                    words.write_text(json.dumps({'words': job['words']}), encoding='utf-8')
                    audio = inputs['instrumental'] if job['kind'] == 'karaoke' else inputs['source']
                    command += ['render', '--words', str(words), '--audio', str(audio), '--output', str(output / 'render.mp4')]
                    if 'cover' in inputs:
                        command += ['--cover', str(inputs['cover'])]
                    names = ['render.mp4']
                self.notify('Processing locally: ' + job['kind'])
                options = {'creationflags': subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == 'nt' else {'start_new_session': True}
                environment = dict(os.environ, OMP_NUM_THREADS='4', MKL_NUM_THREADS='4', HF_HUB_DISABLE_TELEMETRY='1', DO_NOT_TRACK='1')
                with (folder / 'processing.log').open('w', encoding='utf-8') as log:
                    process = subprocess.Popen(command, stdout=log, stderr=log, env=environment, **options)
                    try:
                        while process.poll() is None:
                            if self.cancel.wait(.3):
                                stop_process(process)
                                raise HelperError('Processing cancelled.')
                        if process.returncode:
                            message = (folder / 'processing.log').read_text(encoding='utf-8', errors='replace')[-1800:]
                            raise HelperError('Processing failed: ' + message)
                    finally:
                        if process.poll() is None:
                            stop_process(process)
                hashes = {}
                self.notify('Uploading verified results...')
                for name in names:
                    if self.cancel.is_set():
                        raise HelperError('Processing cancelled.')
                    path = output / name
                    if not 0 < path.stat().st_size <= 95 * 1024**2:
                        raise HelperError('Output size exceeds the limit.')
                    hashes[name] = file_hash(path)
                    self.api.request(endpoint + 'output/' + name + '/', file=path, lease=lease)
                self.api.request(endpoint + 'finish/', lease=lease, data={'hashes': hashes})
                self.notify('Complete. Results are ready for review on the song page.')
        except Exception:
            try:
                self.api.request(endpoint + 'finish/', lease=lease, data={'action': 'fail'})
            except HelperError:
                pass
            raise
        finally:
            heartbeat_stop.set()
            heartbeat.join(timeout=50)

    def run(self):
        try:
            self.notify('Ready for jobs from your account.')
            while not self.stop.is_set():
                job = self.api.request(API + 'claim/', data={})['job']
                if job:
                    self.process(job)
                self.stop.wait(10)
        except Exception as exc:
            self.notify(str(exc))
        finally:
            try:
                self.api.request(API + 'offline/', data={})
            except HelperError:
                pass
            self.notify('__STOPPED__')
