"""Sign a release once or independently verify a checkout or worker ZIP from a trusted laptop."""
import base64
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import zipfile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = '.github/workflows/synthetic.yml'
PROJECT = '263261716/1503401948/main'
PATH = re.compile(r'(loader\.php|README\.md|workflow\.py|run-local\.sh|(?:bal|contracts|controller|desktop|planner|processing|standalone)/(?:web/)?[A-Za-z_0-9-]+\.(?:php|py|js|css|json|html|md|ps1))')


def digest(data):
    return hashlib.sha512(data).hexdigest()


def seal(source, key):
    public = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    for field, value in [('DESK_PUBLIC', base64.b64encode(public).decode()), ('DESK_SEAL', '')]:
        source, count = re.subn("define\\('" + field + "','[^']*'\\);", f"define('{field}','{value}');", source, count=1)
        if count != 1:
            raise ValueError(field)
    return source.replace("define('DESK_SEAL','');", "define('DESK_SEAL','" + digest(source.encode()) + "');", 1)


def manifest(entries, key):
    body = json.dumps(dict(project=PROJECT, workflow=digest(entries[WORKFLOW]),
                           files={p:digest(v) for p,v in entries.items() if PATH.fullmatch(p)},
                           other={p:digest(v) for p,v in entries.items() if not PATH.fullmatch(p)}),
                      sort_keys=True, separators=(',', ':')).encode()
    return json.dumps(dict(message=base64.b64encode(body).decode(),
                           signature=base64.b64encode(key.sign(body)).decode())) + '\n'


def checkout():
    names = subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')
    return {p:(ROOT/p).read_bytes() for p in names if p and p!='release.json'}


def verify(entries, record, full):
    trusted = (ROOT/'loader.php').read_bytes()
    public = re.search(rb"define\('DESK_PUBLIC','([^']+)'", trusted)[1]
    body = base64.b64decode(record['message'],validate=True)
    Ed25519PublicKey.from_public_bytes(base64.b64decode(public)).verify(
        base64.b64decode(record['signature'],validate=True), body)
    data = json.loads(body)
    expected = dict(data['files'])
    if full:
        expected.update(data['other'])
    if (data['project'] != PROJECT or {p:digest(v) for p,v in entries.items()} != expected
            or entries['loader.php'] != trusted):
        raise ValueError('Wrong project, loader, missing, extra or modified files')
    print(f'Verified Ed25519 signature and {len(entries)} SHA-512 hashes for {PROJECT}')


def main():
    if sys.argv[1:] == ['--sign-new']:
        key = Ed25519PrivateKey.generate()
        loader = ROOT/'loader.php'
        loader.write_bytes(seal(loader.read_text(),key).encode())
        (ROOT/'release.json').write_text(manifest(checkout(),key))
    elif len(sys.argv)==2:
        with zipfile.ZipFile(sys.argv[1]) as archive:
            names = archive.namelist()
            if len(names)!=len(set(names)) or sum(f.file_size for f in archive.infolist())>64000000:
                raise ValueError('Invalid bundle')
            verify({n:archive.read(n) for n in names if n!='.manifest'},
                   json.loads(archive.read('.manifest')),False)
        return
    verify(checkout(),json.loads((ROOT/'release.json').read_bytes()),True)


if __name__ == '__main__':
    main()
