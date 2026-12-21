"""Install into an empty web root with fixture GitHub responses, then exercise HTTP."""
import hashlib
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import zipfile

from playwright.sync_api import sync_playwright, expect

from .test_ui import exercise
from .worker import Client, APIError

ROOT = Path(__file__).resolve().parents[1]


def mock_release(home, version, broken=False):
    # Only a temporary test copy reads local files. The shipped loader has fixed HTTPS URLs.
    source = (ROOT/'loader.php').read_text()
    source = source.replace("    $ch = curl_init($url);", """    $mock = dirname(DESK_HOME);
    if (str_contains($url,'/commits/')) return file_get_contents("$mock/commit");
    if (str_contains($url,'/trees/')) return file_get_contents("$mock/tree");
    return file_get_contents("$mock/release.zip");""")
    source = source.replace("define('DESK_VERSION','1.1.1')",f"define('DESK_VERSION','{version}')")
    sha = hashlib.sha256(version.encode()).hexdigest()[:40]
    entries = []
    with zipfile.ZipFile(home/'release.zip','w') as z:
        for folder in ['bal','contracts','controller','desktop','planner','processing','standalone']:
            for path in (ROOT/folder).rglob('*'):
                if path.is_file() and '__pycache__' not in path.parts:
                    entries.append((path.relative_to(ROOT).as_posix(),path.read_bytes()))
        entries.append(('loader.php',source.encode()))
        for name, content in entries:
            z.writestr(f'DJI-mini-pro-5-{sha}/{name}',b'corrupt' if broken and name=='planner/plan.php' else content)
        z.writestr('../../escaped.php',b'ignored')
    tree = [{'path':name,'mode':'100644','type':'blob','size':len(content),
             'sha':hashlib.sha1(f'blob {len(content)}\0'.encode()+content, usedforsecurity=False).hexdigest()}
            for name,content in entries]
    (home/'commit').write_text(json.dumps({'sha':sha,'commit':{'tree':{'sha':sha}}}))
    (home/'tree').write_text(json.dumps({'sha':sha,'tree':tree,'truncated':False}))
    return source


def denied(function, code):
    try:
        function()
    except APIError as error:
        assert error.code == code, error.code
    else:
        raise AssertionError('Expected ' + code)


def test_site(home, url, live):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get('CHROMIUM','/usr/bin/chromium'))
        page = browser.new_page()
        page.set_default_timeout(10000)
        page.on('pageerror', lambda error: print('JS error', error))
        def click(label):
            page.get_by_role('button',name=label,exact=True).click(timeout=90000)
        pin = str(secrets.randbelow(90000000)+10000000)
        page.goto(url)
        page.locator("header img").evaluate("img => img.decode()")
        page.fill('[name=pin]',pin)
        page.fill('[name=confirm]',pin)
        click('Save PIN and install')
        print(page.locator('body').inner_text()[:220])
        expect(page.get_by_text('Open Survey Desk',exact=True)).to_be_visible(timeout=60000)
        assert not (home/'escaped.php').exists()
        assert list((home/'public').iterdir()) == [home/'public'/'loader.php']
        owner = page.context.request
        manifest = owner.get(url+'?manifest=1').json()
        for asset in manifest['icons'] + [{'src':'loader.php?icon=180.png','sizes':'180x180'}]:
            png = owner.get(url.split('?')[0]+'?'+asset['src'].split('?')[1]).body()
            assert png[:8] == b'\x89PNG\r\n\x1a\n'
            assert int.from_bytes(png[16:20], 'big') == int(asset['sizes'].split('x')[0])
        assert owner.get(url+'?icon=survey.ico').body()[:6] == bytes([0,0,1,0,5,0])
        for label in ('Download simulator','Download worker ZIP'):
            with page.expect_download() as event:
                click(label)
            with zipfile.ZipFile(event.value.path()) as z:
                assert z.testzip() is None
                assert 'desktop/icons.json' in z.namelist()
                assert ('__main__.py' if 'simulator' in label else 'standalone/worker.py') in z.namelist()
        client = Client(url)
        denied(client.list,'AUTH_REQUIRED')
        denied(lambda:client.login('000000'),'INVALID_PIN')
        client.login(pin)
        csrf = client.csrf
        client.csrf = 'wrong'
        denied(lambda:client.create('Rejected'),'CSRF')
        client.csrf = csrf
        project = client.create('Worker check', request_id='api-test', max_waypoints=200)
        pid = project['id']
        assert len(project['plan']['parts']) == 2
        denied(lambda:client.published(pid),'NOT_PUBLISHED')
        denied(lambda:client._request('approve',pid,data={}),'FORBIDDEN')
        subprocess.run([os.getenv('WORKER_PYTHON','/usr/bin/python3'),'-c',
            'from standalone.worker import Client,run; import sys; c=Client(sys.argv[1]); c.login(input()); run(c,sys.argv[2],sys.argv[3])',
            url,pid,str(home/'worker')],input=pin+'\n',text=True,check=True)
        result=client.load(pid)['result']
        denied(lambda:client.published(pid),'NOT_PUBLISHED')
        token=owner.get(url+'?api=v1&action=session').json()['csrf']
        response=owner.post(url+'?api=v1&action=approve&id='+pid,headers={'X-CSRF-Token':token},data={'sha256':result['sha256']})
        assert response.status == 200
        assert hashlib.sha256(client.published(pid)).hexdigest()==result['sha256']
        page.get_by_text('Open Survey Desk',exact=True).click()
        page.locator("header img").evaluate("img => img.decode()")
        exercise(page)
        page.goto(url)
        click('Create backup')
        with page.expect_download() as backup:
            click('Download')
        with zipfile.ZipFile(backup.value.path()) as z:
            assert 'projects/catalog.json' in z.namelist()
            assert not any('pin.json' in path or 'sessions/' in path for path in z.namelist())
        if not live:
            mock_release(home,'1.1.2',broken=True)
            click('Update')
            expect(page.locator('.notice')).to_contain_text('Verification failed')
            with page.expect_download() as diagnostic:
                click('Download error log')
            log = Path(diagnostic.value.path()).read_text()
            assert 'INSTALL_RUNTIMEEXCEPTION' in log and pin not in log and token not in log
            assert client.load(pid)['state']=='published'
            mock_release(home,'1.1.2')
            click('Check GitHub')
            expect(page.locator('details').first).to_contain_text('loader.php')
            click('Update')
            expect(page.locator('body')).to_contain_text('Loader 1.1.2')
            assert client.load(pid)['state']=='published'
            page.get_by_role('button',name='Roll back to').click()
            expect(page.locator('body')).to_contain_text('Loader 1.1.1')
            assert client.load(pid)['state']=='published'
        page.get_by_text('Set an optional API PIN').click()
        api_pin='9'+pin
        page.fill('[name=integration]',api_pin)
        page.fill('[name=repeat]',api_pin)
        click('Save API PIN')
        denied(client.list,'AUTH_REQUIRED')
        denied(lambda:client.login(pin),'INVALID_PIN')
        client.login(api_pin)
        assert client.load(pid)['state']=='published'
        # Another PHP site can use the API with its own cookie jar and a separate PIN.
        subprocess.run(['php','-r',r"""
            require 'standalone/SurveyClient.php';
            $api=new SurveyDesk\SurveyClient($argv[1],trim(fgets(STDIN)));
            $job=$api->create("BAL demo",["request_id"=>"bal-demo"]);
            if (!$api->projects() || !str_starts_with($api->download($job["id"],"P01"),"PK")
                || !str_starts_with($api->published($argv[2]),"\x89PNG")) exit(1);
            $api->logout();
        """,url,pid],input=api_pin+'\n',text=True,check=True)
        click('Sign out')
        expect(page.locator('h1')).to_have_text('Sign in')
        page.fill('[name=pin]',pin)
        click('Sign in')
        expect(page.get_by_text('Open Survey Desk',exact=True)).to_be_visible()
        for _ in range(5):
            denied(lambda:client.login('000000'),'INVALID_PIN')
        denied(lambda:client.login(api_pin),'LOCKED')
        browser.close()
        print('PASS single-file install, PIN controls, worker, planner, approval, downloads and backups')
        if not live:
            print('PASS corrupt release rejection, verified update, rollback and project preservation')


def main():
    live = '--live' in sys.argv
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        web = home/'public'
        web.mkdir()
        source = (ROOT/'loader.php').read_text() if live else mock_release(home,'1.1.1')
        (web/'loader.php').write_text(source)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            host='127.0.0.1:'+str(sock.getsockname()[1])
        url='http://'+host+'/loader.php'
        with subprocess.Popen(['php','-S',host,'-t',str(web)],stderr=subprocess.DEVNULL) as server:
            try:
                for _ in range(50):
                    try:
                        connection = HTTPConnection(host, timeout=2)
                        connection.request('GET','/loader.php')
                        with connection.getresponse() as response:
                            assert response.status==200
                        connection.close()
                        break
                    except ConnectionError:
                        time.sleep(.1)
                    except OSError as exc:
                        if getattr(exc,'code',None):
                            raise
                        time.sleep(.1)
                test_site(home,url,live)
            finally:
                server.terminate()


if __name__=='__main__':
    main()
