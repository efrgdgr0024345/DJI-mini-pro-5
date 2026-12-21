<?php
declare(strict_types=1);

// Local test site only. No client path is ever used as a storage path.
header('Cache-Control: no-store');
header('X-Content-Type-Options: nosniff');
header("Content-Security-Policy: default-src 'self'; img-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'");
header('Content-Type: application/json');

function respond($value): never {
    echo json_encode($value, JSON_THROW_ON_ERROR);
    exit;
}
function fail(string $code, int $status = 422): never {
    http_response_code($status);
    respond(['code'=>$code, 'message'=>str_replace('_',' ',strtolower($code)),
             'retryable'=>$status >= 500]);
}
function validID($id): bool {
    return is_string($id) && preg_match('/^[A-Za-z0-9_-]{1,64}$/D', $id);
}
function digest($d): bool {
    return is_string($d) && preg_match('/^[a-f0-9]{64}$/D', $d);
}
function saveJob(array $job): void {
    global $path;
    $data = json_encode($job, JSON_THROW_ON_ERROR | JSON_PRESERVE_ZERO_FRACTION);
    if (file_put_contents("$path.tmp", $data) !== strlen($data) ||
        !rename("$path.tmp", $path)) fail('STORAGE_ERROR', 500);
}
function validatePolygon($geometry): void {
    $rings = $geometry['coordinates'] ?? [];
    if (!is_array($rings) || !array_is_list($rings) || !$rings) fail('INVALID_POLYGON');
    foreach ($rings as $ring) {
        if (!is_array($ring) || !array_is_list($ring) || count($ring)<4 ||
            $ring[0]!==$ring[count($ring)-1]) fail('INVALID_POLYGON');
        foreach ($ring as $point) {
            if (!is_array($point) || !array_is_list($point) || count($point)!==2)
                fail('INVALID_COORDINATES');
            foreach ($point as $value)
                if ((!is_int($value) && !is_float($value)) || !is_finite($value))
                    fail('INVALID_COORDINATES');
            if (abs($point[0])>180 || abs($point[1])>=90) fail('INVALID_COORDINATES');
        }
    }
}
function validateMetadata($meta, $survey): void {
    if (($meta['crs'] ?? null) !== 'EPSG:4326') fail('WRONG_CRS');
    foreach (['source','acquired_at','units','uncertainty'] as $key)
        if (!is_string($meta[$key] ?? null) || trim($meta[$key]) === '') fail('MISSING_PROVENANCE');
    $date = $meta['acquired_at'];
    if (!preg_match('/^(\d{4})-(\d{2})-(\d{2})(T.*)?$/D', $date, $d) ||
        !checkdate((int)$d[2],(int)$d[3],(int)$d[1]) || strtotime($date) === false)
        fail('INVALID_DATE');
    $b = $meta['bounds'] ?? null;
    if (!is_array($b) || !array_is_list($b) || count($b)!==4) fail('INVALID_BOUNDS');
    foreach ($b as $v) if ((!is_int($v) && !is_float($v)) || !is_finite($v)) fail('INVALID_BOUNDS');
    [$w,$s,$e,$n] = $b;
    if ($w < -180 || $e > 180 || $s < -90 || $n > 90 || $w >= $e || $s >= $n)
        fail('INVALID_BOUNDS');
    // Synthetic mosaics are exact north-up crops, not padded tiles.
    $ring = $survey['geometry']['coordinates'][0];
    $x = array_column($ring,0);
    $y = array_column($ring,1);
    foreach ([min($x),min($y),max($x),max($y)] as $i=>$v)
        if (abs($v-$b[$i])>1e-9) fail('MISALIGNED_LAYER');
}
function verifyPNG($file): void {
    $data = file_get_contents($file);
    if (!str_starts_with($data, "\x89PNG\r\n\x1a\n")) fail('INVALID_PNG');
    $hasData = false;
    $hasSurface = false;
    for ($i=8; $i+12<=strlen($data); $i+=12+$size) {
        $size = unpack('N',substr($data,$i,4))[1];
        $type = substr($data,$i+4,4);
        if ($i+12+$size>strlen($data) ||
            hash('crc32b',substr($data,$i+4,$size+4),true)!==substr($data,$i+8+$size,4))
            fail('INVALID_PNG');
        if ($i===8) {
            if ($type!=='IHDR' || $size!==13) fail('INVALID_PNG');
            [$width,$height] = array_values(unpack('N2',substr($data,$i+8,8)));
            if (!$width || !$height || $width*$height>16777216) fail('INVALID_SIZE');
        }
        if ($type==='baLS') {
            if ($hasSurface || $size!==4+4*$width*$height || substr($data,$i+8,4)!=='DSM1')
                fail('INVALID_SURFACE');
            $hasSurface = true;
        }
        if ($type==='IDAT' && $size>0) $hasData=true;
        if ($type==='IEND' && $size===0 && $i+12===strlen($data) && $hasData) return;
    }
    fail('INVALID_PNG');
}

umask(0077);
set_exception_handler(fn(Throwable $err) => fail('INTERNAL_ERROR',500));
$route = parse_url($_SERVER['REQUEST_URI'],PHP_URL_PATH);
if ($route==='/survey-icon.png') {
    $icons=json_decode(file_get_contents(__DIR__.'/../desktop/icons.json'),true,8,JSON_THROW_ON_ERROR);
    header('Content-Type: image/png');
    echo base64_decode($icons['64.png'],true);
    exit;
}
$assets = ['/' => ['index.html','text/html'], '/app.js'=>['app.js','text/javascript'],
           '/style.css'=>['style.css','text/css']];
if (isset($assets[$route])) {
    [$file,$type] = $assets[$route];
    header("Content-Type: $type; charset=utf-8");
    readfile(__DIR__ . "/web/$file");
    exit;
}
$root = getenv('BAL_ROOT');
$a = getenv('BAL_ASSESSMENT');
$device = getenv('BAL_DEVICE');
$assessor = getenv('BAL_ASSESSOR');
if (!validID($a) || !$root || !is_dir($root) || !$device || !$assessor || $device===$assessor)
    fail('SITE_NOT_CONFIGURED', 503);
if ($route==='/health') respond(['ready'=>true]);
$auth = $_SERVER['HTTP_AUTHORIZATION'] ?? '';
$isAssessor = hash_equals("Bearer $assessor", $auth);
if (!$isAssessor && !hash_equals("Bearer $device",$auth)) fail('UNAUTHORISED',401);
if (($_GET['assessment_id'] ?? '')!==$a) fail('WRONG_ASSESSMENT',403);
$s = $_GET['survey_id'] ?? '';
$p = $_GET['part_id'] ?? '';
$r = filter_var($_GET['revision'] ?? '', FILTER_VALIDATE_INT);
if (!validID($s) || !validID($p) || !$r || $r<1) fail('INVALID_ID');

$writes = ['/create','/approve','/progress','/upload'];
if (in_array($route,$writes,true)) {
    if ($_SERVER['REQUEST_METHOD']!=='POST') fail('POST_REQUIRED',405);
    if ($isAssessor !== in_array($route,['/create','/approve'],true)) fail('FORBIDDEN',403);
    if (($_SERVER['CONTENT_LENGTH'] ?? 0)>1048576) fail('TOO_LARGE',413);
    $body = json_decode(file_get_contents('php://input'),true);
    if (!is_array($body)) fail('INVALID_JSON',400);
} elseif ($_SERVER['REQUEST_METHOD']!=='GET') fail('GET_REQUIRED',405);

$base = $root . '/' . hash('sha256', "$a/$s");
$path = "$base.json";
$lock = fopen("$base.lock",'c');
if (!$lock || !flock($lock,LOCK_EX)) fail('LOCK_FAILED',503);
$job = is_file($path) ? json_decode(file_get_contents($path),true,64,JSON_THROW_ON_ERROR) : null;
$latest = $job['survey']['revision'] ?? 0;
if ($r < $latest) fail('STALE_REVISION',409);
if ($route==='/create') {
    $survey = $body['survey'] ?? null;
    if (($survey['assessment_id'] ?? '')!==$a || ($survey['survey_id'] ?? '')!==$s ||
        ($survey['part_id'] ?? '')!==$p || ($survey['revision'] ?? null)!==$r)
        fail('IDENTITY_MISMATCH',403);
    if (($survey['version'] ?? null)!==1 || ($survey['synthetic'] ?? false)!==true ||
        ($survey['state'] ?? '')!=='planned' || ($survey['crs'] ?? '')!=='EPSG:4326' ||
        ($survey['geometry']['type'] ?? '')!=='Polygon') fail('INVALID_SURVEY');
    validatePolygon($survey['geometry']);
    $manifest = $body['parts'] ?? [];
    if (!is_array($manifest) || !array_is_list($manifest)) fail('INVALID_MANIFEST');
    $states = [];
    foreach ($manifest as $part) {
        $id = $part['part_id'] ?? null;
        if (!validID($id) || isset($states[$id]) || !digest($part['sha256'] ?? null) ||
            !is_int($part['bytes'] ?? null) || $part['bytes']<1) fail('INVALID_MANIFEST');
        $states[$id] = 'planned';
    }
    if (!$states) $states[$p]='planned';
    if (!isset($states[$p])) fail('UNKNOWN_PART');
    if ($r===$latest) {
        if ($survey!==$job['survey'] || $manifest!==$job['manifest']) fail('REVISION_CONFLICT',409);
        respond($job);
    }
    $job = ['survey'=>$survey,'state'=>'planned','manifest'=>$manifest,'parts'=>$states,
            'upload'=>null,'approval'=>null];
    saveJob($job);
    respond($job);
}
if ($r!==$latest || !isset($job['parts'][$p])) fail('UNKNOWN_JOB',404);
$png = "$base.$r.png";
$upload = $job['upload'];
$published = $job['state']==='published';

switch ($route) {
case '/job':
    respond($job);
case '/progress':
    $sequence = ['planned','transferred','awaiting_photos','processing'];
    $to = $body['state'] ?? '';
    $next = array_search($to,$sequence,true);
    $old = array_search($job['parts'][$p],$sequence,true);
    if ($next===false || $old===false || $next<$old || $next>$old+1) fail('INVALID_TRANSITION',409);
    $job['parts'][$p] = $to;
    $job['state'] = $sequence[min(array_map(fn($state)=>array_search($state,$sequence,true),$job['parts']))];
    saveJob($job);
    respond($job);
case '/upload':
    if (!in_array($job['state'],['processing','review','published'],true)) fail('NOT_PROCESSING',409);
    $size = $body['bytes'] ?? null;
    $sha = $body['sha256'] ?? '';
    $offset = $body['offset'] ?? null;
    $meta = $body['metadata'] ?? null;
    if (!is_string($body['chunk'] ?? null)) fail('INVALID_CHUNK');
    $chunk = base64_decode($body['chunk'],true);
    if (!is_int($size) || $size<1 || $size>16777216 || !digest($sha) ||
        !is_int($offset) || $offset<0 || $chunk===false || $chunk==='' || strlen($chunk)>262144 ||
        $offset+strlen($chunk)>$size) fail('INVALID_CHUNK');
    if (hash('sha256',$chunk)!==($body['chunk_sha256'] ?? null)) fail('CHUNK_DIGEST_MISMATCH');
    validateMetadata($meta,$job['survey']);
    if (!$upload) $upload = ['bytes'=>$size,'sha256'=>$sha,'offset'=>0,'metadata'=>$meta,'complete'=>false];
    if ($upload['sha256']!==$sha || $upload['bytes']!==$size || $upload['metadata']!==$meta)
        fail('CONTENT_CONFLICT',409);
    if ($offset>$upload['offset']) fail('OFFSET_MISMATCH',409);
    if ($offset<$upload['offset']) {
        if ($offset+strlen($chunk)>$upload['offset'] ||
            file_get_contents($png,false,null,$offset,strlen($chunk))!==$chunk)
            fail('CHUNK_CONFLICT',409);
        respond($upload);
    }
    $file = fopen($png,'c+b');
    if (!$file || !ftruncate($file,$offset) || fseek($file,$offset)!==0 ||
        fwrite($file,$chunk)!==strlen($chunk) || !fflush($file)) fail('STORAGE_ERROR',500);
    fclose($file);
    $upload['offset'] += strlen($chunk);
    if ($upload['offset']===$size) {
        if (hash_file('sha256',$png)!==$sha) fail('DIGEST_MISMATCH');
        verifyPNG($png);
        $upload['complete']=true;
        $job['state']='review';
        $job['parts']=array_fill_keys(array_keys($job['parts']),'review');
    }
    $job['upload']=$upload;
    saveJob($job);
    respond($upload);
case '/approve':
    if (!$upload || !$upload['complete'] || ($body['sha256'] ?? '')!==$upload['sha256'])
        fail('REVIEW_REQUIRED',409);
    if (hash_file('sha256',$png)!==$upload['sha256']) fail('DIGEST_MISMATCH');
    if (!$published) {
        $job['approval']=['at'=>gmdate('c'),'sha256'=>$upload['sha256'],'role'=>'assessor'];
        $job['state']='published';
        $job['parts']=array_fill_keys(array_keys($job['parts']),'published');
        saveJob($job);
    }
    respond($job);
case '/layers':
    respond($published ? [['assessment_id'=>$a,'survey_id'=>$s,'revision'=>$r,
        'metadata'=>$upload['metadata'],'sha256'=>$upload['sha256'],'bytes'=>$upload['bytes'],
        'approval'=>$job['approval']]] : []);
case '/image':
    if (!$published && !($isAssessor && $job['state']==='review')) fail('NOT_PUBLISHED',403);
    if (hash_file('sha256',$png)!==$upload['sha256']) fail('DIGEST_MISMATCH');
    header('Content-Type: image/png');
    readfile($png);
    exit;
default:
    fail('NOT_FOUND',404);
}
