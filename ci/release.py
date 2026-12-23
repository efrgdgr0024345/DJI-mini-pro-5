"""Sign a checked main revision or independently verify a checkout or worker ZIP from a trusted laptop."""
import base64
import hashlib
import json
from pathlib import Path
import re
import os
import argparse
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


def manifest(entries, key, revision):
    body = json.dumps(dict(project=PROJECT, revision=revision, workflow=digest(entries[WORKFLOW]),
                           files={p:digest(v) for p,v in entries.items() if PATH.fullmatch(p)},
                           other={p:digest(v) for p,v in entries.items() if not PATH.fullmatch(p)}),
                      sort_keys=True, separators=(',', ':')).encode()
    return json.dumps(dict(message=base64.b64encode(body).decode(),
                           signature=base64.b64encode(key.sign(body)).decode())) + '\n'


def checkout():
    names = subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')
    return {p:(ROOT/p).read_bytes() for p in names if p}


def verify(entries, record, full, revision=None):
    trusted = (ROOT/'loader.php').read_bytes()
    public = re.search(rb"define\('DESK_PUBLIC','([^']+)'", trusted)[1]
    body = base64.b64decode(record['message'],validate=True)
    Ed25519PublicKey.from_public_bytes(base64.b64decode(public)).verify(
        base64.b64decode(record['signature'],validate=True), body)
    data = json.loads(body)
    expected = dict(data['files'])
    if full:
        expected.update(data['other'])
    if (data['project'] != PROJECT or not re.fullmatch('[0-9a-f]{40}',data['revision'])
            or (revision is not None and data['revision']!=revision)
            or data['workflow']!=data['other'][WORKFLOW] or {p:digest(v) for p,v in entries.items()} != expected
            or entries['loader.php'] != trusted):
        raise ValueError('Wrong project, loader, missing, extra or modified files')
    print(f'Verified Ed25519 signature and {len(entries)} SHA-512 hashes for {PROJECT}')


REPO = 'efrgdgr0024345/DJI-mini-pro-5'


def api(path, **fields):
    args = ['gh','api',f'repos/{REPO}/{path}']
    if fields:
        args.extend(['--method','POST','--input','-'])
    return json.loads(subprocess.check_output(args,input=json.dumps(fields).encode() if fields else None))


def checked_main(sha):
    if api('commits/main')['sha'] != sha:
        raise ValueError('Checkout must be the current main commit')
    runs = api('actions/workflows/460544738/runs?branch=main&event=push&per_page=1')['workflow_runs']
    run = runs[0]
    if (run['repository']['id']!=1503401948 or run['repository']['owner']['id']!=263261716
            or run['workflow_id']!=460544738 or run['head_branch']!='main' or run['event']!='push'
            or run['head_sha']!=sha or run['conclusion']!='success'):
        raise ValueError('Required main workflow has not succeeded')


def publish(entries, sha, encoded):
    if not encoded:
        raise ValueError('Missing protected signing key. No replacement key will be generated.')
    checked_main(sha)
    key = Ed25519PrivateKey.from_private_bytes(base64.b64decode(encoded,validate=True))
    if seal(entries['loader.php'].decode(),key).encode()!=entries['loader.php']:
        raise ValueError('Wrong key or altered loader seal')
    record = manifest(entries,key,sha)
    verify(entries,json.loads(record),True,sha)
    name = 'survey-'+sha
    tag = api('git/tags',tag=name,message=record,object=sha,type='commit')
    api('git/refs',ref='refs/tags/'+name,sha=tag['sha'])


def main():
    encoded = os.environ.pop("SURVEY_SIGNING_KEY","").strip()
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--publish',action='store_true')
    group.add_argument('--candidate',action='store_true')
    parser.add_argument('bundle',nargs='?')
    args = parser.parse_args()
    if args.bundle:
        if args.publish or args.candidate:
            parser.error('Choose one operation')
        with zipfile.ZipFile(args.bundle) as archive:
            names = archive.namelist()
            if len(names)!=len(set(names)) or sum(f.file_size for f in archive.infolist())>64000000:
                raise ValueError('Invalid bundle')
            verify({n:archive.read(n) for n in names if n!='.manifest'},
                   json.loads(archive.read('.manifest')),False)
        return
    entries = checkout()
    sha = subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    if subprocess.check_output(['git','status','--porcelain','-uno'],cwd=ROOT):
        raise ValueError('Use a clean checkout')
    if digest(entries['loader.php']) != entries['ci/loader.sha512'].decode().strip():
        raise ValueError('Public loader changed. Stop for trust anchor review.')
    if args.candidate:
        print('Candidate loader matches the pinned SHA-512. No signature issued.')
    elif args.publish:
        publish(entries,sha,encoded)
    else:
        message = subprocess.check_output(['git','tag','-l','survey-'+sha,'--format=%(contents)'],cwd=ROOT)
        if not message.strip():
            raise ValueError('Fetch the signed survey tag for this checkout first')
        verify(entries,json.loads(message),True,sha)


if __name__ == '__main__':
    main()
