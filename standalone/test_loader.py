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

from ci.release import Ed25519PrivateKey, WORKFLOW, checkout, manifest, seal
from .test_ui import exercise

TEST_KEY = Ed25519PrivateKey.generate()
from .worker import Client, APIError

ROOT = Path(__file__).resolve().parents[1]


def mock_release(home, version, broken=False):
    # Only a temporary test copy reads local files. The shipped loader has fixed HTTPS URLs.
    source = (ROOT/'loader.php').read_text()
    source = source.replace("    $ch = curl_init($url);", """    $mock = dirname(DESK_HOME);
    if (str_contains($url,'/commits/')) return file_get_contents("$mock/commit");
    if (str_contains($url,'/actions/')) return file_get_contents("$mock/runs");
    if (str_contains($url,'/git/ref/')) return json_encode(['object'=>['type'=>'tag','sha'=>str_repeat('a',40)]]);
    if (str_contains($url,'/git/tags/')) {
        $sha=json_decode(file_get_contents("$mock/commit"),true)['sha'];
        return json_encode(['tag'=>'survey-'.$sha,'object'=>['type'=>'commit','sha'=>$sha],'message'=>file_get_contents("$mock/record")]);
    }
    return file_get_contents("$mock/release.zip");""")
    source = seal(source,TEST_KEY)
    sha = hashlib.sha256(version.encode()).hexdigest()[:40]
    entries = checkout()
    entries['loader.php'] = source.encode()
    entries['README.md'] += version.encode()
    (home/'record').write_text(manifest(entries,TEST_KEY,sha))
    with zipfile.ZipFile(home/'release.zip','w') as z:
        for name, content in entries.items():
            z.writestr(f'DJI-mini-pro-5-{sha}/{name}',b'corrupt' if broken and name=='planner/plan.php' else content)
        z.writestr('../../escaped.php',b'ignored')
    (home/'commit').write_text(json.dumps({'sha':sha}))
    run = dict(repository=dict(id=1503401948,owner=dict(id=263261716)),workflow_id=460544738,
               event='push',head_branch='main',head_sha=sha,conclusion='success')
    (home/'runs').write_text(json.dumps(dict(workflow_runs=[run])))
    return source


def denied(function, code):
    try:
        function()
    except APIError as error:
        assert error.code == code, error.code
    else:
        raise AssertionError('Expected ' + code)


def check_plots(page, url, pin):
    geometry=json.loads((ROOT/'contracts/survey.json').read_text())['geometry']
    body=dict(version=1,basemap='https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
              plots=[dict(number=8,classification='Class A Forest',geometry=geometry),
                     dict(number=12,geometry=dict(type='Polygon',coordinates=[
                         [[147.004,-35],[147.0045,-35],[147.0045,-34.999],[147.004,-34.999],[147.004,-35]]]))])
    page.route('https://server.arcgisonline.com/**',lambda route:route.abort())
    page.evaluate("""([url,body])=>{
        const form=document.createElement('form');
        form.action=url+'?app=1&balma=receive'; form.method='post';
        const field=document.createElement('input');
        field.name='survey'; field.value=JSON.stringify(body);
        form.append(field); document.body.append(form); form.submit();
    }""",[url,body])
    page.wait_for_url('**/loader.php?app=1&balma=1')
    page.fill('[name=pin]',pin)
    page.get_by_role('button',name='Sign in').click()
    expect(page.locator('#status')).to_contain_text('2 of 2 plots')
    expect(page.locator('#showPhotos')).to_be_checked()
    assert page.evaluate("""()=>{
        const x=20/111320;
        const samples=photoPoints([[[0,0],[x,0],[x,0.001],[0,0.001]],[[0,0],[2/111320,0]]]);
        return samples.length===7 && samples.every(([lon,lat],i)=>
            Math.abs(lon*111320-[2,10,18,18,10,2,1][i])<0.001 &&
            lat===(i>=3 && i<6 ? 0.001 : 0));
    }""")
    for count in [2,1]:
        if count==1:
            page.get_by_role('button',name='Plot 8').click()
            page.fill('#spacing','8')
            page.get_by_role('button',name='Replan',exact=True).click()
            expect(page.locator('#status')).to_contain_text('8 m spacing')
        with page.expect_download() as event:
            page.locator('#export').click()
        xml=Path(event.value.path()).read_text()
        assert xml.count('<Point>')==int(page.locator('#photoCount').inner_text().replace(',',''))>0
        assert xml.count('<color>ffff9b33</color>')==2
        assert page.evaluate(r"""([file,count])=>{
            const doc=new DOMParser().parseFromString(file,'application/xml');
            const folders=[...doc.querySelectorAll('Folder')];
            const coords=node=>node.querySelector('LineString coordinates').textContent.trim().split(/\s+/);
            const pieces=[...doc.querySelectorAll('Folder LineString')].map(node=>coords(node.parentNode));
            const combined=coords(doc.querySelector('Document > Placemark'));
            const joined=pieces.flatMap((part,i)=>i?part.slice(1):part);
            const styles=[...doc.querySelectorAll('Folder Placemark')].filter(p=>p.querySelector('LineString'))
                .map(p=>p.querySelector('styleUrl').textContent);
            return pieces.length>=3 && pieces.every((part,i)=>!i||part[0]===pieces[i-1].at(-1)) &&
                styles.every((style,i)=>style===(i%2?'#transit':'#track')) &&
                joined.join(' ')===combined.join(' ') &&
                !doc.querySelector('parsererror') && folders.length===count &&
                folders.every(f=>f.querySelector('LineString')) && !!doc.querySelector('innerBoundaryIs');
        }""",[xml,count])
    expect(page.locator('#mission')).to_be_disabled()
    page.locator('#launch').click()
    page.locator('#map').click(position={'x':90,'y':140})
    expect(page.locator('#missionStatus')).to_contain_text('highest terrain')
    page.fill('#highest','58')
    expect(page.locator('#mission')).to_be_disabled()
    page.fill('#highest','25')
    expect(page.locator('#mission')).to_be_enabled()
    page.once('dialog',lambda dialog:dialog.accept())
    with page.expect_download() as mission:
        page.locator('#mission').click()
    with zipfile.ZipFile(mission.value.path()) as z:
        route = z.read('wpmz/waylines.wpml').decode()
    page.locator('#showPhotos').uncheck()
    with page.expect_download() as preview:
        page.locator('#export').click()
    kml=Path(preview.value.path()).read_text()
    assert '<Point>' not in kml
    assert page.evaluate("""([wpml,kml])=>{
        const parse=text=>new DOMParser().parseFromString(text,'application/xml');
        const mission=parse(wpml), preview=parse(kml);
        const points=[...mission.querySelectorAll('Point coordinates')].map(c=>c.textContent.split(',').map(Number));
        const chain=preview.querySelector('Document > Placemark coordinates').textContent.split(' ').map(c=>c.split(',').map(Number));
        return points.length>2 && chain.length===points.length+1 &&
          [...mission.getElementsByTagNameNS('*','executeHeight')].every(h=>Number(h.textContent)===60) &&
          chain.every(([x,y,z],i)=>z===60 && Math.hypot(x-points[i%points.length][0],y-points[i%points.length][1])<1e-8);
    }""",[route,kml])
    page.goto(url)
    page.get_by_text('Sign out').click()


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
        web_manifest = owner.get(url+'?manifest=1').json()
        for asset in web_manifest['icons'] + [{'src':'loader.php?icon=180.png','sizes':'180x180'}]:
            png = owner.get(url.split('?')[0]+'?'+asset['src'].split('?')[1]).body()
            assert png[:8] == b'\x89PNG\r\n\x1a\n'
            assert int.from_bytes(png[16:20], 'big') == int(asset['sizes'].split('x')[0])
        assert owner.get(url+'?icon=survey.ico').body()[:6] == bytes([0,0,1,0,5,0])
        for label in ('Download simulator','Download worker ZIP'):
            with page.expect_download() as event:
                click(label)
            if live and label=='Download worker ZIP':
                subprocess.run([sys.executable,'ci/release.py',str(event.value.path())],check=True)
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
            previous = (home/'record').read_text()
            original = (home/'public/loader.php').read_bytes()
            mock_release(home,'2.4.1',broken=True)
            runs = (home/'runs').read_text()
            for wrong in (runs.replace('success','failure'),runs.replace('1503401948','123')):
                (home/'runs').write_text(wrong)
                click('Update')
                expect(page.locator('.notice')).to_contain_text('have not passed')
            (home/'runs').write_text(runs)
            record = (home/'record').read_text()
            (home/'record').write_text(previous)
            click('Update')
            expect(page.locator('.notice')).to_contain_text('Wrong project')
            (home/'record').write_text(manifest(checkout(),Ed25519PrivateKey.generate(),json.loads((home/'commit').read_text())['sha']))
            click('Update')
            expect(page.locator('.notice')).to_contain_text('Verification failed')
            (home/'record').write_text(record.replace('"signature": "', '"signature": "XX'))
            click('Update')
            expect(page.locator('.notice')).to_contain_text('Verification failed')
            (home/'record').write_text(record)
            click('Update')
            expect(page.locator('.notice')).to_contain_text('Verification failed')
            with page.expect_download() as diagnostic:
                click('Download error log')
            log = Path(diagnostic.value.path()).read_text()
            assert 'INSTALL_RUNTIMEEXCEPTION' in log and pin not in log and token not in log
            assert client.load(pid)['state']=='published'
            mock_release(home,'2.4.1')
            click('Check GitHub')
            expect(page.locator('details').first).to_contain_text('README.md')
            click('Update')
            expect(page.locator('body')).to_contain_text('Installed '+hashlib.sha256(b'2.4.1').hexdigest()[:10])
            assert client.load(pid)['state']=='published'
            page.get_by_role('button',name='Roll back to').click()
            expect(page.locator('body')).to_contain_text('Loader 3.0.0')
            assert (home/'public/loader.php').read_bytes()==original
            assert client.load(pid)['state']=='published'
            active = next(home.glob('*/active.json'))
            folder = active.parent/'releases'/json.loads(active.read_text())['active']
            extra = folder/'unapproved.php'
            extra.write_text('<?php exit;')
            page.goto(url)
            expect(page.locator('body')).to_contain_text('Unverified release disabled')
            extra.unlink()
            (folder/'standalone/app.php').write_text('<?php exit;')
            page.goto(url+'?app=1')
            expect(page.locator('body')).to_contain_text('Unverified release disabled')
            click('Install')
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
        check_plots(page,url,pin)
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
        source = (ROOT/'loader.php').read_text() if live else mock_release(home,'2.4.0')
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
