"""Simulate shared hosting restrictions without changing host configuration."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time
import unittest
from http.client import HTTPConnection


class StartupTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.parent = Path(tmp.name)
        self.web = self.parent / 'public_html'
        self.web.mkdir()
        shutil.copy(Path(__file__).resolve().parents[1] / 'loader.php', self.web)
        self.private = self.parent / 'permitted'
        self.private.mkdir()
        suffix = hashlib.sha256(str(self.web).encode()).hexdigest()[:16]
        self.home = self.parent / ('.survey-desk-' + suffix)

    @contextmanager
    def host(self, *, private=None, restrict=False, auto=False):
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
            address = '127.0.0.1:' + str(port)
        options = []
        if restrict:
            options += ['-d', 'open_basedir=' + os.pathsep.join(map(str, [self.web, self.private]))]
        if auto:
            options += ['-d', 'session.auto_start=1', '-d', 'session.save_path=' + str(self.private)]
        env = dict(os.environ, SURVEY_DESK_PRIVATE_ROOT=str(private or ''))
        with subprocess.Popen(['php', *options, '-S', address, '-t', str(self.web)],
                              env=env, stderr=subprocess.DEVNULL) as proc:
            try:
                for _ in range(60):
                    try:
                        with socket.create_connection(('127.0.0.1', port),timeout=.5):
                            break
                    except OSError:
                        time.sleep(.05)
                yield address + '/'
            finally:
                proc.terminate()

    def fetch(self, url, status):
        address, resource = url.split('/', 1)
        connection = HTTPConnection(address, timeout=5)
        try:
            connection.request('GET', '/' + resource)
            with connection.getresponse() as response:
                data = response.read().decode()
                self.assertEqual(response.status, status, data[:150])
                return data
        finally:
            connection.close()

    def test_storage_restriction_and_recovery(self):
        with self.host(restrict=True) as url:
            page = self.fetch(url+'loader.php?pin=do-not-store',503)
            self.assertIn('STORAGE_RESTRICTED', page)
            fallback = self.web/'survey-desk-errors.php'
            log = fallback.read_text()
            self.assertIn('STORAGE_RESTRICTED',log)
            self.assertNotIn('do-not-store',log)
            self.assertNotIn(str(self.web),log)
            self.assertEqual(self.fetch(url+fallback.name,404),'')
        with self.host(private=self.private, restrict=True) as url:
            self.assertIn('Set your PIN',self.fetch(url+'loader.php',200))
            self.assertTrue((self.private/self.home.name/'sessions').is_dir())

    def test_reject_public_storage(self):
        with self.host(private=self.web) as url:
            self.assertIn('INVALID_PRIVATE_ROOT',self.fetch(url+'loader.php',503))
            self.assertFalse((self.web/self.home.name).exists())

    def test_bad_state_logged_privately(self):
        self.home.mkdir()
        (self.home/'active.json').write_text('broken')
        with self.host() as url:
            self.assertIn('INVALID_STATE',self.fetch(url+'loader.php',503))
        self.assertIn('INVALID_STATE',(self.home/'survey-desk-error.log').read_text())
        self.assertEqual(list(self.web.iterdir()),[self.web/'loader.php'])

    def test_unsigned_code_is_disabled_before_execution(self):
        release = 'f'*40+'-'+'0'*12
        folder = self.home/'releases'/release
        folder.mkdir(parents=True)
        (self.home/'active.json').write_text(json.dumps({'active':release}))
        (folder/'loader.php').write_text('<?php\n'+'\n'*30+'}\n')
        with self.host() as url:
            self.assertIn('Set your PIN',self.fetch(url+'loader.php',200))
        log = (self.home/'survey-desk-error.log').read_text()
        self.assertIn('RELEASE_INTEGRITY',log)
        (self.web/'loader.php').write_bytes((self.web/'loader.php').read_bytes()+b' ')
        with self.host() as url:
            self.assertIn('LOADER_HASH',self.fetch(url+'loader.php',503))

    def test_public_syntax_checker(self):
        shutil.copy(Path(__file__).with_name('check-loader.php'), self.web)
        with self.host() as url:
            self.assertIn('SYNTAX_OK',self.fetch(url+'check-loader.php',200))
            (self.web/'loader.php').write_text('<?php'+'\n'*31+'}\n')
            result = self.fetch(url+'check-loader.php',200)
            self.assertIn('PUBLIC_LOADER_PARSE',result)
            self.assertIn('line=32',result)
            self.assertIn('line=32',(self.web/'survey-desk-errors.php').read_text())
            self.assertEqual(self.fetch(url+'survey-desk-errors.php',404),'')

    def test_host_auto_session(self):
        with self.host(auto=True) as url:
            self.assertIn('Set your PIN', self.fetch(url+'loader.php',200))
            self.assertTrue(list((self.home/'sessions').glob('sess_*')))
