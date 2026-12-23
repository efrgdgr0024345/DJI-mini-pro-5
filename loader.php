<?php
declare(strict_types=1);

// Upload only this file. Restrict first access until the owner PIN has been set.
@ini_set('display_errors', '0');
umask(0077);
header('Cache-Control: no-store');
header('X-Content-Type-Options: nosniff');
header('Referrer-Policy: no-referrer');
header('X-Frame-Options: DENY');

// This block also runs under the old public bootstrap when it includes a newer release.
if (!function_exists('deskRecord')) {
    // Log only controlled codes and locations. Never persist request data or raw PHP messages.
    function deskRecord(string $event, int $line, string $file = 'loader.php'): string {
        $source = basename($file);
        if (!in_array($source,['loader.php','app.php','api.php','plan.php','geometry.php'],true)) {
            $source = 'runtime';
        }
        $code = preg_replace('/[^A-Z0-9_]/','_',substr($event,0,64));
        $entry = sprintf("%s %s PHP=%d source=%s line=%d\n",gmdate('c'),$code,PHP_VERSION_ID,$source,$line);
        $guard = "<?php http_response_code(404); exit; ?>\n";
        $targets = [];
        if (defined('DESK_HOME')) $targets[DESK_HOME.'/survey-desk-error.log'] = '';
        $targets[__DIR__.'/survey-desk-errors.php'] = $guard;
        foreach ($targets as $path=>$prefix) {
            if (@is_link($path)) continue;
            $handle = @fopen($path,'a+b');
            if (!$handle) continue;
            try {
                if (!@flock($handle,LOCK_EX)) continue;
                $stat = fstat($handle);
                if (!$stat || ($stat['mode'] & 0170000)!==0100000 || $stat['nlink']!==1) continue;
                rewind($handle);
                if ($prefix && $stat['size'] && fread($handle,strlen($prefix))!==$prefix) continue;
                if ($stat['size']>524288 && !ftruncate($handle,0)) continue;
                $record = ($stat['size']===0 || $stat['size']>524288 ? $prefix : '').$entry;
                if (@fwrite($handle,$record)===strlen($record) && @fflush($handle)) return basename($path);
            } finally {
                fclose($handle);
            }
        }
        if (function_exists('error_log') && @error_log('Survey Desk '.trim($entry))) return 'hosting PHP error log';
        return 'unavailable (check write permissions)';
    }
    function deskStop(int $status, string $code, string $help, int $line, string $file='loader.php'): void {
        $log = deskRecord($code,$line,$file);
        if (!headers_sent()) {
            http_response_code($status);
            if (isset($_GET['api'])) {
                header('Content-Type: application/json');
                exit(json_encode(['code'=>$code,'message'=>$help]));
            }
            header('Content-Type: text/plain; charset=utf-8');
        }
        exit("Survey Desk [$code]\n$help\nError log: $log\n");
    }
    set_exception_handler(static function(Throwable $error): void {
        deskStop(500, 'UNCAUGHT_'.strtoupper(get_class($error)),
            'Check private storage and PHP requirements.', $error->getLine(),$error->getFile());
    });
    register_shutdown_function(static function(): void {
        $error = error_get_last();
        if ($error && in_array($error['type'],[E_ERROR,E_PARSE,E_COMPILE_ERROR,E_CORE_ERROR,E_USER_ERROR],true)) {
            deskRecord('PHP_FATAL_'.$error['type'],$error['line'],$error['file']);
        }
    });
    set_error_handler(static function($level,$message,$file,$line) {
        if (!(error_reporting() & $level)) return false;
        deskRecord('PHP_WARNING_'.$level,$line,$file);
        return true;
    }, E_WARNING | E_USER_WARNING);
}

if (!defined('DESK_SEAL')) {
    define('DESK_SEAL','e49c657854e5870de711a5d5e54ac4ed4cc19bd79946784abc600c7030fd9ed0be06c8e6149cf489212153e1fca27c6f5843c71c492f43abd63a35e722633ae4');
    define('DESK_PUBLIC','RI3rW8VUkEC/YA3AQOzy6i9nLg1SL1CZQj740bvNr6I=');
    function deskSealed(string $source): bool {
        $normal = str_replace("define('DESK_SEAL','".DESK_SEAL."');", "define('DESK_SEAL','');", $source, $count);
        return $count===1 && hash_equals(DESK_SEAL, hash('sha512',$normal));
    }
    function deskSigned(array $record, string $revision): array {
        $body = base64_decode($record['message']??'',true);
        $sig = base64_decode($record['signature']??'',true);
        if (!$body || strlen((string)$sig)!==64 ||
            !sodium_crypto_sign_verify_detached($sig,$body,base64_decode(DESK_PUBLIC,true))) {
            throw new RuntimeException('Verification failed. Release signature rejected. Keep your trusted loader.');
        }
        $data = json_decode($body,true,32,JSON_THROW_ON_ERROR);
        if (($data['project']??null)!=='263261716/1503401948/main' ||
            !preg_match('/^[a-f0-9]{40}$/D',$revision) || ($data['revision']??null)!==$revision ||
            ($data['files']['loader.php']??null)!==hash_file('sha512',__FILE__) ||
            !isset($data['other']['.github/workflows/synthetic.yml']) ||
            ($data['workflow']??null)!==$data['other']['.github/workflows/synthetic.yml']) {
            throw new RuntimeException('Wrong project or incomplete manifest.');
        }
        return $data;
    }
    function deskVerifyFolder(string $path): array {
        if (is_link($path) || !is_file("$path/.manifest") || is_link("$path/.manifest")) {
            throw new RuntimeException('Missing release manifest.');
        }
        $data = deskSigned(json_decode(file_get_contents("$path/.manifest"),true,32,JSON_THROW_ON_ERROR),substr(basename($path),0,40));
        $missing = $data['files'];
        $items = new RecursiveIteratorIterator(new RecursiveDirectoryIterator($path,FilesystemIterator::SKIP_DOTS),
            RecursiveIteratorIterator::SELF_FIRST);
        foreach ($items as $item) {
            if ($item->isLink()) throw new RuntimeException('Linked release entry.');
            if ($item->isDir()) continue;
            $name = substr($item->getPathname(),strlen($path)+1);
            if ($name==='.manifest') continue;
            if (!$item->isFile() || !isset($missing[$name]) || !hash_equals($missing[$name],hash_file('sha512',$item->getPathname()))) {
                throw new RuntimeException('Unexpected or modified release file.');
            }
            unset($missing[$name]);
        }
        if ($missing) throw new RuntimeException('Missing release files.');
        return $data['files'];
    }
    if (defined('DESK_HOME')) deskStop(503,'BOOTSTRAP_UPDATE','Replace the public loader.php with the signed release loader.',__LINE__);
    if (!deskSealed(file_get_contents(__FILE__))) deskStop(503,'LOADER_HASH','Replace loader.php with the unmodified download.',__LINE__);
    if (!function_exists('sodium_crypto_sign_verify_detached')) deskStop(503,'SODIUM','Enable the PHP Sodium extension.',__LINE__);
}

if (!defined('DESK_HOME')) {
    $tls = !empty($_SERVER['HTTPS']) && strtolower($_SERVER['HTTPS']) !== 'off';
    $local = PHP_SAPI === 'cli-server' && in_array($_SERVER['REMOTE_ADDR'], ['127.0.0.1','::1'], true)
        && preg_match('/^(localhost|127\.0\.0\.1)(:\d+)?$/D', $_SERVER['HTTP_HOST'] ?? '');
    if (!$tls && !$local) {
        deskStop(403,'HTTPS_REQUIRED','Open loader.php over HTTPS.',__LINE__);
    }
    if (PHP_VERSION_ID < 80100) deskStop(500,'PHP_VERSION','Select PHP 8.1 or later for this domain.',__LINE__);
    $web = @realpath($_SERVER['DOCUMENT_ROOT'] ?? '');
    if (!$web || $web==='/') deskStop(500,'DOCUMENT_ROOT','Check the website document root.',__LINE__);
    // Keep existing installations at exactly the same location. Allow an explicit private
    // parent on hosts that restrict PHP to specific directories with open_basedir.
    $parent = str_contains($web,'/public_html/') ? explode('/public_html/',$web,2)[0] : dirname($web);
    $custom = getenv('SURVEY_DESK_PRIVATE_ROOT');
    $suffix = '/.survey-desk-'.substr(hash('sha256', __DIR__),0,16);
    if ($custom!==false && $custom!=='') {
        $resolved = @realpath($custom);
        if (!str_starts_with($custom,'/') || !$resolved || !@is_dir($resolved) ||
            str_starts_with($resolved.'/', $web.'/') || str_contains($resolved.'/','/public_html/')) {
            deskStop(503,'INVALID_PRIVATE_ROOT','Choose an existing private folder outside the website.',__LINE__);
        }
        if ($parent!==$resolved && @is_file($parent.$suffix.'/pin.json')) {
            deskStop(503,'EXISTING_INSTALL','Keep the original private folder or migrate it before changing storage.',__LINE__);
        }
        $parent=$resolved;
    }
    $home=$parent.$suffix;
    if (@is_link($home)) deskStop(503,'STORAGE_LINK','A private folder cannot be a symbolic link.',__LINE__);
    if (!@is_dir($home) && !@mkdir($home,0700) && !@is_dir($home)) {
        $restricted = str_contains(error_get_last()['message']??'','open_basedir');
        deskStop(503,$restricted?'STORAGE_RESTRICTED':'STORAGE_CREATE',
            'Allow PHP to create private storage above the site, or set SURVEY_DESK_PRIVATE_ROOT to an allowed private directory.',__LINE__);
    }
    if (@realpath($home)!==$home || !@is_writable($home)) {
        deskStop(503,'STORAGE_ACCESS','Check the private directory owner and PHP write permissions.',__LINE__);
    }
    define('DESK_HOME', $home);
    define('DESK_TLS', $tls);
    $lock = @fopen($home.'/desk.lock','c');
    if (!$lock || !flock($lock,LOCK_EX)) deskStop(503,'STORAGE_LOCK','Check private storage and file locking.',__LINE__);
    $stateFile = $home.'/active.json';
    $state = is_file($stateFile) ? json_decode(file_get_contents($stateFile),true) : [];
    if (!is_array($state)) deskStop(503,'INVALID_STATE','Inspect active.json in private storage.',__LINE__);
    $release = '';
    if (isset($state['active'])) {
        if (!is_string($state['active']) || !preg_match('/^[a-f0-9]{40}-[a-f0-9]{12}$/D',$state['active'])) {
            deskStop(503,'INVALID_RELEASE','Inspect the private release identifier.',__LINE__);
        }
        $release = $home.'/releases/'.$state['active'];
        try {
            deskVerifyFolder($release);
        } catch (Throwable $problem) {
            // Never execute legacy, unverified or damaged code. Keep the PIN and projects for repair.
            deskRecord('RELEASE_INTEGRITY',__LINE__);
            $release = '';
            $repair = true;
        }
    }
}
if (!defined('DESK_HOME')) exit;
if (!defined('DESK_RUNTIME')) {
define('DESK_RUNTIME', true);
define('DESK_REPO','efrgdgr0024345/DJI-mini-pro-5');
define('DESK_VERSION','3.0.0');
define('DESK_MARK', <<<'MARK'
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" width="128" height="128">
  <defs>
    <linearGradient id="field" x2=".8" y2="1">
      <stop stop-color="#087868"/><stop offset="1" stop-color="#092e34"/>
    </linearGradient>
  </defs>
  <rect width="128" height="128" rx="29" fill="url(#field)"/>
  <g fill="none" stroke="#4bc2a0" stroke-width="1.5" opacity=".27">
    <path d="M3 87Q37 62 36 19L40 0M12 98Q51 61 49 30L54 0M26 108Q63 70 64 30L68 0M60 128Q73 77 126 62M76 128Q88 91 128 78M92 128Q104 101 128 96"/>
  </g>
  <g stroke="#c5f78e" fill="#0d4644" stroke-width="8">
    <path d="M32 32L96 96M96 32L32 96" stroke-width="11"/>
    <circle cx="32" cy="32" r="15"/><circle cx="96" cy="32" r="15"/>
    <circle cx="32" cy="96" r="15"/><circle cx="96" cy="96" r="15"/>
  </g>
  <path d="M64 95C59 89 40 69 40 56a24 24 0 1 1 48 0C88 69 69 89 64 95Z" fill="#fbfff6" stroke="#104541" stroke-width="4"/>
  <circle cx="64" cy="56" r="12" fill="#104541"/>
  <circle cx="64" cy="56" r="7" fill="#ffae50"/>
</svg>
MARK
);
define('DESK_REQUIRED',[
    'loader.php','standalone/app.php','standalone/api.php','standalone/worker.py',
    'contracts/survey.json','planner/plan.php','planner/geometry.php',
    'desktop/__init__.py','desktop/server.py','desktop/simulator.py','desktop/index.html',
    'desktop/app.js','desktop/style.css','processing/__init__.py','processing/card.py',
    'processing/raster.py','controller/__init__.py','controller/adapter.py'
]);

function deskCheck(bool $ok, string $reason): void {
    if (!$ok) throw new RuntimeException($reason);
}
function deskDir(string $path): void {
    deskCheck(!is_link($path) && (is_dir($path) || mkdir($path,0700,true)), 'Private storage unavailable.');
}
function deskSave(string $file, array $value): void {
    $text = json_encode($value, JSON_THROW_ON_ERROR);
    $tmp = $file.'.'.bin2hex(random_bytes(6));
    deskCheck(file_put_contents($tmp,$text) === strlen($text) && rename($tmp,$file), 'Could not save private state.');
}
function deskSend(array $body, int $status=200): never {
    http_response_code($status);
    header('Content-Type: application/json');
    echo json_encode($body, JSON_THROW_ON_ERROR);
    exit;
}
function deskDownload(string $file, string $name): never {
    deskCheck(is_file($file) && !is_link($file),'Download unavailable.');
    header('Content-Type: application/octet-stream');
    header('Content-Disposition: attachment; filename="'.$name.'"');
    header('Content-Length: '.filesize($file));
    readfile($file);
    exit;
}
function deskGit(string $url, int $limit): string {
    deskCheck(function_exists('curl_init'), 'Enable the PHP cURL extension.');
    $ch = curl_init($url);
    $data = '';
    curl_setopt_array($ch, [
        CURLOPT_USERAGENT=>'SurveyDesk/'.DESK_VERSION, CURLOPT_PROTOCOLS=>CURLPROTO_HTTPS,
        CURLOPT_SSL_VERIFYPEER=>true, CURLOPT_SSL_VERIFYHOST=>2, CURLOPT_FOLLOWLOCATION=>false, CURLOPT_TIMEOUT=>35, CURLOPT_CONNECTTIMEOUT=>10,
        CURLOPT_WRITEFUNCTION=>static function($ch,$part) use (&$data,$limit) {
            if (strlen($data)+strlen($part)>$limit) return 0;
            $data .= $part;
            return strlen($part);
        }
    ]);
    $ok = curl_exec($ch);
    $code = curl_getinfo($ch,CURLINFO_HTTP_CODE);
    if ($code===404 && str_contains($url,'/git/ref/tags/')) {
        throw new RuntimeException('This revision has no signed release yet. Keep your current installation and retry later.');
    }
    if (!$ok || $code!==200) deskRecord('GITHUB_HTTP_'.$code.'_CURL_'.curl_errno($ch),__LINE__);
    deskCheck($ok && $code === 200, "GitHub download failed (HTTP $code). Check connectivity or rate limits.");
    return $data;
}
function deskTracked(string $name): bool {
    return (bool)preg_match('~^(loader\.php|README\.md|workflow\.py|run-local\.sh|(?:bal|contracts|controller|desktop|planner|processing|standalone)/(?:web/)?[A-Za-z_0-9-]+\.(?:php|py|js|css|json|html|md|ps1))$~D',$name);
}
function deskRemote(): array {
    $base = 'https://api.github.com/repos/'.DESK_REPO;
    $head = json_decode(deskGit($base.'/commits/main', 4000000),true);
    $sha = $head['sha'] ?? '';
    deskCheck((bool)preg_match('/^[a-f0-9]{40}$/D',$sha), 'Invalid GitHub revision.');
    $runs = json_decode(deskGit($base.'/actions/workflows/460544738/runs?branch=main&event=push&per_page=1',500000),true);
    $run = $runs['workflow_runs'][0]??[];
    deskCheck(($run['repository']['id']??0)===1503401948 && ($run['repository']['owner']['id']??0)===263261716 &&
        ($run['workflow_id']??0)===460544738 && ($run['head_branch']??'')==='main' && ($run['event']??'')==='push' &&
        ($run['head_sha']??'')===$sha && ($run['conclusion']??'')==='success',
        'GitHub checks for this revision have not passed. Retry after the main workflow succeeds.');
    // The annotated tag is untrusted transport. Verify the signed revision independently.
    $tag = 'survey-'.$sha;
    $ref = json_decode(deskGit($base.'/git/ref/tags/'.$tag,50000),true,32,JSON_THROW_ON_ERROR);
    $oid = $ref['object']['sha']??'';
    deskCheck(($ref['object']['type']??'')==='tag' && preg_match('/^[a-f0-9]{40}$/D',$oid),'Invalid release reference.');
    $object = json_decode(deskGit($base.'/git/tags/'.$oid,500000),true,32,JSON_THROW_ON_ERROR);
    deskCheck(($object['tag']??'')===$tag && ($object['object']['type']??'')==='commit' &&
        ($object['object']['sha']??'')===$sha,'Wrong release revision.');
    $record = json_decode($object['message'],true,32,JSON_THROW_ON_ERROR);
    $data = deskSigned($record,$sha);
    $files = $data['files'];
    foreach ($files as $file=>$digest) deskCheck(deskTracked($file) && preg_match('/^[a-f0-9]{128}$/D',$digest),'Invalid release path or digest.');
    deskCheck(!array_diff(DESK_REQUIRED,array_keys($files)), 'Incomplete release.');
    return ['sha'=>$sha,'files'=>$files,'record'=>$record,'other'=>$data['other']];
}
function deskChanges(array $remote, string $release): array {
    $old = $release && is_file($release.'/.manifest') ? deskVerifyFolder($release) : [];
    $changes = ['added'=>[], 'changed'=>[], 'removed'=>array_values(array_diff(array_keys($old),array_keys($remote['files'])))];
    foreach ($remote['files'] as $path=>$hash) {
        if (!isset($old[$path])) $changes['added'][] = $path;
        elseif (!is_file("$release/$path") || deskHash(file_get_contents("$release/$path")) !== $hash)
            $changes['changed'][] = $path;
    }
    return $changes;
}
function deskHash(string $data): string {
    return hash('sha512',$data);
}
function deskStage(array $remote): string {
    $sha = $remote['sha'];
    $archive = deskGit('https://codeload.github.com/'.DESK_REPO.'/zip/'.$sha, 32000000);
    $id = $sha.'-'.bin2hex(random_bytes(6));
    $tmp = DESK_HOME.'/'.$id.'.zip';
    $dir = DESK_HOME.'/releases/'.$id;
    deskDir($dir);
    try {
        deskCheck(file_put_contents($tmp,$archive)===strlen($archive),'Archive storage failed.');
        $zip = new ZipArchive();
        deskCheck($zip->open($tmp)===true,'Invalid release archive.');
        $prefix = basename(DESK_REPO)."-$sha/";
        foreach ($remote['other'] as $path=>$digest) {
            $bytes = $zip->getFromName($prefix.$path,16000000);
            deskCheck(is_string($bytes) && deskHash($bytes)===$digest,'Project integrity failure.');
        }
        // Never extract a path chosen by the ZIP. Only read exact regular files from the Git tree.
        foreach ($remote['files'] as $name=>$hash) {
            $content = $zip->getFromName($prefix.$name,3000001);
            deskCheck(is_string($content) && deskHash($content)===$hash, "Verification failed for $name.");
            if (str_ends_with($name,'.php')) token_get_all($content,TOKEN_PARSE);
            $file = "$dir/$name";
            deskDir(dirname($file));
            deskCheck(file_put_contents($file,$content)===strlen($content) &&
                deskHash(file_get_contents($file))===$hash,'Release write verification failed.');
        }
        $zip->close();
        deskSave($dir.'/.manifest',$remote['record']);
        return $id;
    } finally {
        if (is_file($tmp)) unlink($tmp);
    }
}
function deskPack(string $root, string $prefix, ZipArchive $zip): void {
    $files = new RecursiveIteratorIterator(new RecursiveDirectoryIterator($root,FilesystemIterator::SKIP_DOTS));
    foreach ($files as $file) {
        deskCheck(!$file->isLink() && $file->isFile(), 'Unexpected entry in private storage.');
        $rel = substr($file->getPathname(),strlen($root)+1);
        deskCheck($zip->addFile($file->getPathname(),$prefix.$rel),'ZIP entry failed.');
    }
}
function deskBackup(string $release, bool $projects): string {
    $name = gmdate('Ymd-His').'-'.bin2hex(random_bytes(4)).'.zip';
    $file = DESK_HOME.'/backups/'.$name;
    $zip = new ZipArchive();
    deskCheck($zip->open($file.'.tmp',ZipArchive::CREATE|ZipArchive::EXCL)===true,'Backup creation failed.');
    if ($release) deskPack($release,'release/',$zip);
    if ($projects) deskPack(DESK_HOME.'/projects','projects/',$zip);
    deskCheck($zip->close() && rename($file.'.tmp',$file),'Backup failed. Check available storage.');
    return $name;
}
function deskDemo(string $release): string {
    $file = DESK_HOME.'/survey-desk.pyz';
    $zip = new ZipArchive();
    deskCheck($zip->open($file.'.tmp',ZipArchive::CREATE|ZipArchive::OVERWRITE)===true,'Packaging failed.');
    $zip->addFromString('__main__.py',"import sys\nsys.argv.append('--demo')\nfrom desktop.server import main\nmain()\n");
    foreach (['__init__.py','server.py','simulator.py','index.html','app.js','style.css','icons.json'] as $part)
        deskCheck($zip->addFile($release.'/desktop/'.$part,'desktop/'.$part),'Desktop file missing.');
    deskCheck($zip->close() && rename($file.'.tmp',$file),'Packaging failed.');
    return $file;
}
function deskEscape(mixed $v): string {
    return htmlspecialchars((string)$v, ENT_QUOTES|ENT_SUBSTITUTE,'UTF-8');
}
function deskAuthError(int $status, string $code, string $message): never {
    if (isset($_GET['api'])) deskSend(compact('code','message'),$status);
    $_SESSION['notice']=$message;
    header('Location: '.(($_POST['returnPlots']??'')==='1'?'loader.php?app=1&balma=1':'loader.php'),true,303);
    exit;
}
function deskSignin(string $pin, bool $admin, bool $setup): void {
    $file = DESK_HOME.'/pin.json';
    $auth = is_file($file) ? json_decode(file_get_contents($file),true,16,JSON_THROW_ON_ERROR) : null;
    if ($setup) {
        deskCheck($auth===null && !file_exists($file), 'Already configured.');
        deskCheck((bool)preg_match('/^[0-9]{6,12}$/D',$pin) && $pin===($_POST['confirm']??null),
            'Enter matching PINs of 6 to 12 digits.');
        $auth=['hash'=>password_hash($pin,PASSWORD_DEFAULT)];
    } else {
        if (!$auth) deskAuthError(403,'SETUP_REQUIRED','Finish setup in the browser.');
        if (($auth['until']??0)>time()) deskAuthError(429,'LOCKED','Too many attempts. Try again in 5 minutes.');
        $expected = $admin ? $auth['hash'] : ($auth['api_hash']??$auth['hash']);
        if (!password_verify($pin,$expected)) {
            $auth['failed']=($auth['failed']??0)+1;
            if ($auth['failed']>=5) {
                $auth['until']=time()+300;
                $auth['failed']=0;
            }
            deskSave($file,$auth);
            deskAuthError(401,'INVALID_PIN','Incorrect PIN.');
        }
    }
    unset($auth['until'],$auth['failed']);
    deskSave($file,$auth);
    session_regenerate_id(true);
    $_SESSION=['csrf'=>bin2hex(random_bytes(24)), 'seen'=>time(), 'admin'=>$admin, 'epoch'=>$auth['epoch']??0];
}
function deskSwitch(string $id, array $state, bool $repair=false): void {
    $path = DESK_HOME.'/releases/'.$id;
    deskCheck((bool)preg_match('/^[a-f0-9]{40}-[a-f0-9]{12}$/D',$id),'Invalid revision.');
    $manifest = deskVerifyFolder($path);
    deskCheck(!array_diff(DESK_REQUIRED,array_keys($manifest)), 'Incomplete release.');
    deskSave(DESK_HOME.'/active.json',['active'=>$id,'previous'=>$repair ? null : ($state['active']??null)]);
}
function deskForm(string $action,string $label,string $extra=''): string {
    return '<form method="post" action="loader.php"><input type="hidden" name="csrf" value="'.deskEscape($_SESSION['csrf']).
        '"><input type="hidden" name="action" value="'.$action.'">'.$extra.'<button>'.deskEscape($label).'</button></form>';
}
}

// Public branding also works before a PIN has been set. No session or API access needed.
if (isset($_GET['icon'])) {
    $icon = $_GET['icon'];
    if ($icon==='mark') {
        header('Content-Type: image/svg+xml');
        echo DESK_MARK;
        exit;
    }
    if ($release && in_array($icon,['64.png','180.png','192.png','512.png','survey.ico'],true)) {
        $icons = json_decode(file_get_contents($release.'/desktop/icons.json'),true,8,JSON_THROW_ON_ERROR);
        header('Content-Type: '.($icon==='survey.ico'?'image/x-icon':'image/png'));
        if ($icon==='survey.ico') header('Content-Disposition: attachment; filename="Survey Desk.ico"');
        echo base64_decode($icons[$icon], true);
        exit;
    }
    http_response_code(404);
    exit;
}
if (isset($_GET['manifest']) && $release) {
    header('Content-Type: application/manifest+json');
    echo json_encode(['name'=>'Survey Desk','short_name'=>'Survey Desk','start_url'=>'loader.php?app=1',
        'display'=>'standalone','background_color'=>'#f2f5f0','theme_color'=>'#123c3c',
        'icons'=>array_map(fn($n)=>['src'=>"loader.php?icon=$n.png",'type'=>'image/png','sizes'=>"{$n}x{$n}"],[192,512])]);
    exit;
}
$iconLinks = '<link rel="icon" type="image/svg+xml" href="loader.php?icon=mark">';
if ($release) {
    $iconLinks .= '<link rel="apple-touch-icon" sizes="180x180" href="loader.php?icon=180.png">'.
        '<link rel="manifest" href="loader.php?manifest=1">';
}
$nonce = base64_encode(random_bytes(18));
header("Content-Security-Policy: default-src 'none'; manifest-src 'self'; script-src 'nonce-$nonce'; style-src 'nonce-$nonce'; img-src 'self' blob: data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'");
// A cross-site POST must not open or replace a Strict session. Bridge only
// inert input into this tab, then authenticate and call the same-origin API.
if (($_GET['balma']??'')==='receive' && $_SERVER['REQUEST_METHOD']==='POST') {
    $input = $_POST['survey']??null;
    if (!is_string($input) || !$input || strlen($input)>1048576) {
        http_response_code(400);
        exit('No valid BALMA survey. Return to BALMA and send up to 1 MB.');
    }
    header('Content-Type: text/html; charset=utf-8');
    echo '<!doctype html><title>Opening Survey Desk</title><p>Opening Survey Desk…</p><script nonce="'.$nonce.'">
    try {
        sessionStorage.setItem("balma.plan",JSON.stringify({time:Date.now(),data:'.
        json_encode($input,JSON_HEX_TAG|JSON_THROW_ON_ERROR).'}));
        location.replace("loader.php?app=1&balma=1");
    } catch { document.querySelector("p").textContent="Allow tab storage and retry from BALMA."; }
    </script>';
    exit;
}
if (!function_exists('session_start')) deskStop(500,'SESSION_EXTENSION','Enable PHP sessions.',__LINE__);
if (session_status()===PHP_SESSION_ACTIVE) {
    // Some cPanel configurations auto-start the host session before the script runs.
    session_write_close();
    session_id('');
}
deskDir($home.'/backups');
deskDir($home.'/projects');
deskDir($home.'/sessions');
session_save_path($home.'/sessions');
session_name('Desk'.substr(hash('sha256',$home),0,12));
session_set_cookie_params(['path'=>rtrim(dirname($_SERVER['SCRIPT_NAME']),'/').'/', 'secure'=>DESK_TLS,
    'httponly'=>true,'samesite'=>'Strict']);
if (!session_start(['use_strict_mode'=>1,'use_only_cookies'=>1,'gc_maxlifetime'=>1800])) {
    deskStop(503,'SESSION_START','Check PHP session settings and private directory access.',__LINE__);
}
if (time()-($_SESSION['seen']??time())>1800) $_SESSION=[];
$csrf = $_SESSION['csrf'] ??= bin2hex(random_bytes(24));
if (isset($_SESSION['seen'])) {
    $policy = json_decode(file_get_contents($home.'/pin.json'),true,16,JSON_THROW_ON_ERROR);
    if (($_SESSION['epoch']??0)!==($policy['epoch']??0)) {
        $_SESSION=[];
        $csrf=$_SESSION['csrf']=bin2hex(random_bytes(24));
    }
}
$authenticated = isset($_SESSION['seen']);
if ($authenticated) $_SESSION['seen']=time();
$admin = $authenticated && ($_SESSION['admin']??false);
$setup = !file_exists($home.'/pin.json');
$api = isset($_GET['api']);
$post = $_SERVER['REQUEST_METHOD']==='POST';
if ($post) {
    $token = $api ? ($_SERVER['HTTP_X_CSRF_TOKEN']??'') : ($_POST['csrf']??'');
    if (!is_string($token) || !hash_equals($csrf,$token)) deskAuthError(403,'CSRF','Refresh and try again.');
}
$dataDir = $home.'/projects';
define('STANDALONE_AUTHORIZED', $authenticated);
if ($api) {
    if ($_GET['api']!=='v1') deskSend(['code'=>'UNKNOWN_VERSION','message'=>'Use v1.'],404);
    $action = $_GET['action']??'';
    if ($action==='session') deskSend(compact('authenticated','csrf'));
    if ($action==='login' && $post) {
        $input = json_decode(file_get_contents('php://input',false,null,0,1024),true);
        deskSignin(is_string($input['pin']??null)?$input['pin']:'',false,false);
        deskSend(['authenticated'=>true,'csrf'=>$_SESSION['csrf']]);
    }
    if (!$authenticated) deskAuthError(401,'AUTH_REQUIRED','Sign in first.');
    if ($action==='logout' && $post) {
        session_destroy();
        deskSend(['authenticated'=>false]);
    }
    if (!$admin && !in_array($action,['list','load','create','download','upload','published'],true))
        deskAuthError(403,'FORBIDDEN','Browser review required.');
    if (!$release) deskAuthError(503,'NOT_INSTALLED','Install from the dashboard.');
    require $release.'/standalone/api.php';
    exit;
}
if ($admin && $release && isset($_GET['app'])) {
    if (($_GET['balma']??'')==='1') {
        header("Content-Security-Policy: default-src 'none'; script-src 'nonce-$nonce'; style-src 'nonce-$nonce'; img-src 'self' https://server.arcgisonline.com; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'");
        require $release.'/standalone/plot-view.php';
        exit;
    }
    require $release.'/standalone/app.php';
    exit;
}
$notice = $_SESSION['notice']??'';
unset($_SESSION['notice']);
if ($post) {
    $op = $_POST['action']??'';
    try {
        if ($op==='logout') {
            session_destroy();
            header('Location: loader.php',true,303);
            exit;
        }
        if ($op==='setup' || $op==='login') {
            deskSignin((string)($_POST['pin']??''),true,$op==='setup');
            $op = $op==='setup' ? 'install' : 'check';
            $admin=true;
        }
        deskCheck($admin, 'Sign in first.');
        switch ($op) {
            case 'check':
            case 'install':
                foreach (['curl','zip','tokenizer','dom'] as $ext)
                    deskCheck(extension_loaded($ext),"Enable the PHP $ext extension.");
                $remote=deskRemote();
                $changes=deskChanges($remote,$release);
                $_SESSION['check']=['sha'=>$remote['sha'],'changes'=>$changes,'time'=>time()];
                $notice='Checked GitHub main.';
                if ($op==='install') {
                    if ($release && $remote['sha']===substr($state['active'],0,40) && !array_filter($changes)) {
                        $notice='Already up to date.';
                        break;
                    }
                    $next=deskStage($remote);
                    if ($release) deskBackup($release,true);
                    elseif (!empty($repair)) {
                        // Preserve projects without copying unverified executable files into the backup.
                        deskBackup('',true);
                    }
                    deskSwitch($next,$state,!empty($repair));
                    unset($_SESSION['check']);
                    $notice='Installed verified revision '.substr($remote['sha'],0,10).'.';
                }
                break;
            case 'api-pin':
                $pin = $_POST['integration']??'';
                deskCheck(is_string($pin) && preg_match('/^[0-9]{6,12}$/D',$pin) &&
                    $pin===($_POST['repeat']??null) && !password_verify($pin,$policy['hash']),
                    'Choose a separate API PIN and confirm it with matching digits.');
                $policy['api_hash']=password_hash($pin,PASSWORD_DEFAULT);
                $policy['epoch']=($policy['epoch']??0)+1;
                deskSave($home.'/pin.json',$policy);
                $_SESSION['epoch']=$policy['epoch'];
                $notice='API PIN saved. Other sessions expired. Use this PIN for workers and external integrations.';
                break;
            case 'backup':
                deskCheck((bool)$release,'Install first.');
                $notice='Created '.deskBackup($release,isset($_POST['projects'])).'.';
                break;
            case 'rollback':
                deskCheck(!empty($state['previous']),'No previous release.');
                deskBackup($release,true);
                deskSwitch($state['previous'],$state);
                unset($_SESSION['check']);
                $notice='Previous release activated. Projects preserved.';
                break;
            case 'log':
                deskDownload($home.'/survey-desk-error.log','survey-desk-error.log');
            case 'download':
                $file = $_POST['file']??'';
                deskCheck((bool)preg_match('/^[0-9]{8}-[0-9]{6}-[a-f0-9]{8}\.zip$/D',$file),'Invalid backup.');
                deskDownload($home.'/backups/'.$file,$file);
            case 'demo':
                deskCheck((bool)$release,'Install first.');
                deskDownload(deskDemo($release),'survey-desk.pyz');
            case 'source':
                deskCheck((bool)$release,'Install first.');
                $bundle = $home.'/worker.zip';
                $zip = new ZipArchive();
                deskCheck($zip->open($bundle,ZipArchive::CREATE|ZipArchive::OVERWRITE)===true,'Cannot create worker package.');
                deskPack($release,'',$zip);
                deskCheck($zip->close(),'Cannot finish worker package.');
                deskDownload($bundle,'survey-worker.zip');
            default:
                $notice='Unknown operation.';
        }
    } catch (Throwable $err) {
        $step=in_array($op,['install','check','backup','rollback','source','demo','download','log','api-pin','setup','login'],true) ? strtoupper($op) : 'REQUEST';
        deskRecord($step.'_'.strtoupper(get_class($err)), $err->getLine(),$err->getFile());
        $notice=$err instanceof RuntimeException ? $err->getMessage() : 'Operation failed. Check PHP extensions, release compatibility and disk space.';
    }
    if ($admin && ($release || isset($next)) && ($_POST['returnPlots']??'')==='1') {
        header('Location: loader.php?app=1&balma=1',true,303);
        exit;
    }
    $_SESSION['notice']=$notice;
    header('Location: '.(($_POST['returnPlots']??'')==='1'?'loader.php?app=1&balma=1':'loader.php'),true,303);
    exit;
}
$check=$_SESSION['check']??null;
$backups=array_reverse(glob($home.'/backups/*.zip')?:[]);
?>
<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Survey Desk · Maintenance</title>
<?= $iconLinks ?>
<style nonce="<?= $nonce ?>">
*{box-sizing:border-box}body{margin:0;background:#f2f5f0;color:#173838;font:16px/1.52 system-ui,sans-serif}
main,header>div{width:min(94%,980px);margin:auto}header{background:#123c3c;color:white}
header>div,.row{display:flex;gap:12px;align-items:center;justify-content:space-between;flex-wrap:wrap}
header>div{padding:16px 0}header b{font-size:21px}header b{display:flex;align-items:center;gap:10px}
main{padding:32px 0 70px}h1{font-size:clamp(27px,4vw,38px);letter-spacing:-1px;margin:0 0 15px}
h2{margin:0 0 10px;font-size:20px}small{font-weight:700;letter-spacing:.1em;text-transform:uppercase}
section,.notice{border:1px solid #d1ded5;border-radius:16px;padding:24px;background:white;margin:0 0 18px}
.notice{background:#e4f5d7;overflow-wrap:anywhere}.signin{max-width:460px;margin:7vh auto}
button,.primary,input{font:inherit;padding:11px 16px;border-radius:8px;border:1px solid #aec8bd}
button,.primary{background:#006455;color:white;cursor:pointer;text-decoration:none;border:0;font-weight:650}
button:hover,.primary:hover{background:#004c42}header button{color:white;background:#23524d}
input[type=password]{display:block;width:100%;margin:6px 0 16px}.signin button{width:100%}
p{color:#496460}code{overflow-wrap:anywhere}summary{cursor:pointer}form label{margin-right:12px}
.flex{display:flex;gap:10px;flex-wrap:wrap;align-items:center}.grid{display:grid;grid-template-columns:1fr 1fr;gap:18px}
.grid section{min-width:0}.backup{border-top:1px solid #d1ded5;padding:12px 0}
output{display:block;font-weight:bold;margin:12px 0}a{color:#006455}progress{accent-color:#006455}
@media(max-width:720px){.grid{display:block}section{padding:18px}main{padding-top:20px}}
</style></head><body>
<header><div><b><img width="38" height="38" alt="" src="loader.php?icon=mark">Survey Desk</b><?= $admin ? deskForm('logout','Sign out') : '<small>Maintenance</small>' ?></div></header>
<main>
<?php if ($notice): ?><div class="notice" role="status"><?= deskEscape($notice) ?></div><?php endif ?>
<?php if (!$admin): ?>
<section class="signin"><small><?= $setup?'First installation':'Owner access' ?></small>
<h1><?= $setup?'Set your PIN':'Sign in' ?></h1>
<?php if ($setup): ?><p>Choose 6–12 digits. The installer will download the public project from GitHub and verify its files.</p><?php endif ?>
<?= deskForm($setup?'setup':'login',$setup?'Save PIN and install':'Sign in',
    (($_GET['balma']??'')==='1'?'<input type="hidden" name="returnPlots" value="1">':'').
    '<label>PIN<input type="password" inputmode="numeric" name="pin" required pattern="[0-9]{6,12}" autocomplete="'.($setup?'new-password':'current-password').'"></label>'.
    ($setup?'<label>Confirm PIN<input type="password" inputmode="numeric" name="confirm" required autocomplete="new-password"></label>':'')) ?>
</section>
<?php else: ?>
<small>Administration · Synthetic surveys</small>
<div class="row"><h1>Survey workspace</h1>
<?php if ($release): ?><a class="primary" href="loader.php?app=1">Open Survey Desk</a><?php endif ?></div>
<section><h2>Installation</h2>
<code><?= DESK_REPO ?> / main</code>
<p>Installed <b><?= $release?substr($state['active'],0,10):'—' ?></b> · Loader <?= DESK_VERSION ?>
<?php if ($check): ?> · Latest <b><?= deskEscape(substr($check['sha'],0,10)) ?></b> · Checked <?= gmdate('Y-m-d H:i',$check['time']) ?> UTC</p>
<details><summary><?php foreach ($check['changes'] as $kind=>$names) echo count($names).' '.$kind.' &nbsp; '; ?></summary>
<?php foreach ($check['changes'] as $kind=>$names) foreach ($names as $name) echo '<div>'.deskEscape("$kind · $name").'</div>'; ?>
</details>
<?php endif ?>
<p><?php if (!empty($repair)): ?>Unverified release disabled. Select Install to restore signed code. Your PIN and projects are retained.<?php elseif ($release): ?>Ed25519 signature and SHA-512 file checks passed.<?php endif ?></p>
<div class="flex"><?= deskForm('check','Check GitHub') ?><?= deskForm('install',$release?'Update':'Install') ?>
<?php if ($release && !empty($state['previous'])) echo deskForm('rollback','Roll back to '.substr($state['previous'],0,10)); ?></div>
</section>
<?php if ($release): ?>
<div class="grid"><section><h2>Desktop companion</h2><p>Run the portable simulator with Python 3.10 or later. No controller is needed.</p>
<?= deskForm('demo','Download simulator') ?>
<p><a href="loader.php?icon=survey.ico" download>Windows shortcut icon</a></p></section>
<section><h2>Processing worker</h2><p>Download the Python worker and API client. Configure it with this installer URL and your PIN at runtime.</p>
<?= deskForm('source','Download worker ZIP') ?></section></div>
<section><h2>API access</h2>
<p><?= isset($policy['api_hash'])?'A separate PIN is active for integrations.':'The API currently uses your sign-in PIN. Set a separate PIN before connecting another project.' ?>
API sessions can submit surveys and fetch approved results across this installation. Only the owner can approve results and manage releases.</p>
<details><summary><?= isset($policy['api_hash'])?'Change API PIN':'Set an optional API PIN' ?></summary>
<?= deskForm('api-pin','Save API PIN',
    '<label>API PIN<input type="password" name="integration" autocomplete="new-password" required pattern="[0-9]{6,12}" inputmode="numeric"></label>'.
    '<label>Confirm API PIN<input type="password" name="repeat" autocomplete="new-password" required pattern="[0-9]{6,12}" inputmode="numeric"></label>') ?>
</details></section>
<section><h2>Private backups</h2>
<?= deskForm('backup','Create backup','<label><input type="checkbox" name="projects" checked> Include surveys and results</label>') ?>
<p>PINs and sessions are excluded. Keep downloaded copies private.</p>
<?php foreach ($backups as $backup): ?><div class="row backup"><code><?= deskEscape(basename($backup)) ?> · <?= round(filesize($backup)/1024) ?> KB</code>
<?= deskForm('download','Download','<input type="hidden" name="file" value="'.deskEscape(basename($backup)).'">') ?></div><?php endforeach ?>
</section>
<?php endif ?>
<section><h2>Diagnostics</h2>
<?php if (is_file($home.'/survey-desk-error.log')) echo deskForm('log','Download error log'); ?>
<p>PHP <?= PHP_VERSION ?> · Private storage writable · <?= DESK_TLS?'HTTPS':'Loopback' ?></p>
<?php foreach (['curl','tokenizer','zip','dom','openssl'] as $ext) echo $ext.(extension_loaded($ext)?' ✓':' missing').' &nbsp; '; ?>
<p>API v1 · <code>loader.php?api=v1&amp;action=session</code></p>
<p>Worker endpoint · <code id="endpoint"></code></p>
<p>RC 2 transfer is simulated. The local worker handles GDAL processing. No live device or flight is connected to this server.</p></section>
<?php endif ?>
<output aria-live="polite"></output>
</main><script nonce="<?= $nonce ?>">
const endpoint=document.querySelector('#endpoint');
if(endpoint) endpoint.textContent=new URL('loader.php',location.href).href;
for (const form of document.forms) form.addEventListener('submit',()=>{
  if (['source','demo','download'].includes(form.elements.action.value)) return;
  form.querySelector('button').disabled=true;
  const status=document.querySelector('output');
  status.textContent='Working… Please keep this page open. ';
  status.append(document.createElement('progress'));
  form.after(status);
});
</script></body></html>
