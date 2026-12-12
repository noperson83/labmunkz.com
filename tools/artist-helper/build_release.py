"""Build the source-only helper download from the checked-in application files."""
import hashlib
import json
from pathlib import Path
import zipfile

root = Path(__file__).resolve().parent
names = ['helper_app.py', 'helper_client.py', 'bootstrap.py', 'Start-Windows.cmd',
         'Start-Mac.command', 'requirements.txt', 'NOTICE.txt', 'lyric_pipeline.py']
contents = {name: (root/name).read_bytes() for name in names}
hashes = {name: hashlib.sha256(data).hexdigest() for name, data in contents.items()}
contents['SHA256SUMS.json'] = json.dumps(hashes, indent=2).replace('\n', '\r\n').encode('utf-8')
destination = root.parents[1]/'static/downloads/labmunkz-helper-0.1.1.zip'
destination.parent.mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile(destination, 'w', zipfile.ZIP_DEFLATED) as archive:
    for name, data in contents.items():
        info = zipfile.ZipInfo('LabMunkzHelper/'+name)
        info.create_system = 3
        info.external_attr = ((0o755 if name.endswith('.command') else 0o644) | 0o100000) << 16
        archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
print(json.dumps({'archive': str(destination), 'sha256': hashlib.sha256(destination.read_bytes()).hexdigest()}))
