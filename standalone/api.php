<?php
declare(strict_types=1);

namespace StandaloneSurvey;

// Only the authenticated session dispatcher may include this private release file.
if (!defined('STANDALONE_AUTHORIZED') || STANDALONE_AUTHORIZED !== true) {
    http_response_code(404);
    exit;
}
require_once __DIR__.'/../planner/plan.php';

function emit(array $data): never
{
    header('Content-Type: application/json; charset=utf-8');
    echo json_encode($data, JSON_THROW_ON_ERROR | JSON_UNESCAPED_SLASHES);
    exit;
}

function reject(string $code, int $status = 422, string $message = ''): never
{
    http_response_code($status);
    emit(['code'=>$code, 'message'=>$message ?: ucfirst(strtolower(str_replace('_',' ',$code))),
          'retryable'=>$status >= 500]);
}

function atomicWrite(string $path, string $bytes): void
{
    $tmp = $path . '.new';
    if (file_put_contents($tmp, $bytes) !== strlen($bytes) || !rename($tmp, $path)) {
        reject('STORAGE_FAILED', 500);
    }
}

function readJson(string $file): array
{
    return json_decode(file_get_contents($file), true, 64, JSON_THROW_ON_ERROR);
}

function saveProject(string $dir, array $project): void
{
    atomicWrite("$dir/project.json", json_encode($project, JSON_THROW_ON_ERROR | JSON_PRESERVE_ZERO_FRACTION));
}

function sendFile(string $path, string $digest, string $type): never
{
    if (!is_file($path) || hash_file('sha256', $path) !== $digest) reject('INTEGRITY_FAILURE', 409);
    header("Content-Type: $type");
    header('Content-Length: '.filesize($path));
    if ($type !== 'image/png') header('Content-Disposition: attachment; filename="'.basename($path).'"');
    readfile($path);
    exit;
}

function canonical(mixed $input): mixed
{
    if (!is_array($input)) return $input;
    if (!array_is_list($input)) ksort($input);
    return array_map(__NAMESPACE__.'\\canonical', $input);
}

function prepare(array $body): array
{
    $name = is_string($body['name'] ?? null) ? trim($body['name']) : '';
    if ($name === '' || strlen($name)>160 || preg_match('/[[:cntrl:]]/', $name)) reject('INVALID_NAME');
    if (array_key_exists('survey', $body)) {
        if (array_diff(array_keys($body), ['name','survey'])) reject('AMBIGUOUS_REQUEST');
        $survey = $body['survey'];
    } else {
        $survey = readJson(__DIR__.'/../contracts/survey.json');
        $request = $body['request_id'] ?? bin2hex(random_bytes(16));
        if (!is_string($request) || !preg_match('/^[A-Za-z0-9_-]{1,64}$/D',$request)) {
            reject('INVALID_REQUEST_ID');
        }
        $survey['assessment_id'] = 'A-'.$request;
        $survey['survey_id'] = 'S-'.$request;
        $survey['revision'] = 1;
        $options = ['altitude_m','max_waypoints','geometry','battery_s'];
        $camera = ['interval_s','front_overlap','side_overlap'];
        if (array_diff(array_keys($body), ['name','request_id'], $options, $camera)) reject('UNKNOWN_OPTION');
        foreach ($options as $k) if (isset($body[$k])) $survey[$k] = $body[$k];
        foreach ($camera as $k) if (isset($body[$k])) $survey['capture'][$k] = $body[$k];
    }
    foreach (['assessment_id','survey_id'] as $key) {
        if (!is_string($survey[$key] ?? null) || !preg_match('/^[A-Za-z0-9_-]{1,80}$/D',$survey[$key])) {
            reject('INVALID_IDENTITY');
        }
    }
    if (!is_int($survey['revision'] ?? null) || $survey['revision']<1 ||
        ($survey['synthetic'] ?? null)!==true || ($survey['artifacts'] ?? [])!==[]) {
        reject('INVALID_SURVEY');
    }
    return [$name, $survey];
}

function checkPng(string $png): void
{
    if (!str_starts_with($png, "\x89PNG\r\n\x1a\n")) reject('INVALID_PNG');
    $pixels = false;
    for ($i=8; $i+12<=strlen($png); $i+=12+$length) {
        $length = unpack('N',substr($png,$i,4))[1];
        $kind = substr($png,$i+4,4);
        if ($i+12+$length>strlen($png) ||
            hash('crc32b',substr($png,$i+4,$length+4),true)!==substr($png,$i+8+$length,4)) {
            reject('INVALID_PNG');
        }
        if ($i===8) {
            if ($kind!=='IHDR' || $length!==13) reject('INVALID_PNG');
            foreach (unpack('N2',substr($png,$i+8,8)) as $dimension) {
                if (!$dimension || $dimension>4096) reject('INVALID_SIZE');
            }
        }
        if ($kind==='IDAT' && $length>0) $pixels = true;
        if ($kind==='IEND' && $length===0 && $i+12===strlen($png) && $pixels) return;
    }
    reject('INVALID_PNG');
}

function resultFor(array $body, array $survey): array
{
    $meta = $body['metadata'] ?? null;
    if (($meta['crs'] ?? null)!=='EPSG:4326') reject('INVALID_CRS');
    foreach (['units','source','acquired_at','uncertainty'] as $key) {
        if (!is_string($meta[$key] ?? null) || trim($meta[$key])==='') reject('MISSING_PROVENANCE');
    }
    if (!preg_match('/^(\d{4})-(\d{2})-(\d{2})(T.*)?$/D', $meta['acquired_at'], $d) ||
        !checkdate((int)$d[2],(int)$d[3],(int)$d[1]) || strtotime($meta['acquired_at'])===false) {
        reject('INVALID_DATE');
    }
    $b = $meta['bounds'] ?? null;
    if (!is_array($b) || !array_is_list($b) || count($b)!==4) reject('INVALID_BOUNDS');
    $ring = $survey['geometry']['coordinates'][0];
    $x = array_column($ring,0);
    $y = array_column($ring,1);
    foreach ([min($x),min($y),max($x),max($y)] as $i=>$v) {
        if ((!is_int($b[$i]) && !is_float($b[$i])) || abs($b[$i]-$v)>1e-9) reject('MISALIGNED_LAYER');
    }
    $png = is_string($body['png'] ?? null) ? base64_decode($body['png'],true) : false;
    if (!$png || strlen($png)>4194304) reject('INVALID_SIZE');
    $sha = hash('sha256',$png);
    if (($body['sha256'] ?? null)!==$sha) reject('DIGEST_MISMATCH');
    checkPng($png);
    return [$png,['sha256'=>$sha,'bytes'=>strlen($png),'metadata'=>$meta]];
}

function serve(string $dataDir): never
{
    header('Cache-Control: no-store');
    header('X-Content-Type-Options: nosniff');
    $action = $_GET['action'] ?? '';
    $write = in_array($action,['create','upload','approve','plots','mission'],true);
    if (!$write && !in_array($action,['list','load','image','published','download'],true)) {
        reject('UNKNOWN_ACTION',404);
    }
    if ($_SERVER['REQUEST_METHOD']!==($write ? 'POST' : 'GET')) reject('METHOD_NOT_ALLOWED',405);
    if ($write) {
        $limit = $action==='upload' ? 6000000 : (in_array($action,['plots','mission'],true) ? 1100000 : 131072);
        $raw = file_get_contents('php://input',false,null,0,$limit+1);
        if (strlen($raw)>$limit) reject('TOO_LARGE',413);
        $body = json_decode($raw,true,32);
        unset($raw);
        if (!is_array($body) || array_is_list($body)) reject('INVALID_JSON',400);
    }

    if (in_array($action,['plots','mission'],true)) {
        require_once __DIR__.'/plots.php';
        try {
            $plan = plotPreview($body);
            if ($action==='mission') {
                require_once __DIR__.'/mission.php';
                $kmz = missionArchive($plan,$body,$dataDir);
                header('Content-Type: application/vnd.google-earth.kmz');
                header('Content-Disposition: attachment; filename="Survey-Desk-review.kmz"');
                echo $kmz;
                exit;
            }
            emit($plan);
        } catch (\InvalidArgumentException $error) {
            reject('INVALID_PLOTS',422,$error->getMessage());
        }
    }
    $root = $dataDir;
    if (!is_dir($root) || is_link($root)) reject('STORAGE_FAILED',500);
    $lock = fopen("$root/projects.lock",'c');
    if (!$lock || !flock($lock, $write ? LOCK_EX : LOCK_SH)) reject('STORAGE_BUSY',503);
    $catalogFile = "$root/catalog.json";
    $catalog = is_file($catalogFile) ? readJson($catalogFile) : [];
    if ($action==='list') {
        $rows = array_values($catalog);
        usort($rows,fn($a,$b)=>strcmp($b['created_at'],$a['created_at']));
        emit(['projects'=>$rows]);
    }
    if ($action==='create') {
        [$name,$survey] = prepare($body);
        $identity = hash('sha256',$survey['assessment_id'].'/'.$survey['survey_id']);
        $id = hash('sha256',$identity.'/'.$survey['revision']);
        $previous = $catalog[$identity] ?? null;
        if ($previous && $previous['revision']>$survey['revision']) reject('STALE_REVISION',409);
        $dir = "$root/$id";
        if ($previous && $previous['id']===$id) {
            $existing = readJson("$dir/project.json");
            if ($existing['name']!==$name || canonical($existing['survey'])!==canonical($survey)) {
                reject('REVISION_CONFLICT',409);
            }
            emit($existing);
        }
        try {
            $plan = \SurveyPlanner\plan($survey,$dir);
        } catch (\InvalidArgumentException $e) {
            reject('INVALID_PLAN',422,$e->getMessage());
        } catch (\TypeError $e) {
            reject('INVALID_SURVEY');
        }
        foreach ($plan['parts'] as &$part) unset($part['path']);
        unset($part);
        $summary = ['id'=>$id,'name'=>$name,'created_at'=>gmdate('c'),'state'=>'planned',
                    'revision'=>$survey['revision'],'assessment_id'=>$survey['assessment_id'],
                    'survey_id'=>$survey['survey_id']];
        $project = $summary + ['survey'=>$survey,'plan'=>$plan,'result'=>null];
    } else {
        $id = $_GET['id'] ?? '';
        if (!is_string($id) || !preg_match('/^[a-f0-9]{64}$/D',$id)) reject('INVALID_PROJECT_ID');
        $dir = "$root/$id";
        if (!is_file("$dir/project.json")) reject('UNKNOWN_PROJECT',404);
        $project = readJson("$dir/project.json");
        $identity = hash('sha256',$project['assessment_id'].'/'.$project['survey_id']);
        if (($catalog[$identity]['id'] ?? null)!==$id) reject('STALE_REVISION',409);
        $summary = $catalog[$identity];
        switch ($action) {
        case 'load':
            emit($project);
        case 'download':
            foreach ($project['plan']['parts'] as $part) {
                if ($part['part_id']===($_GET['part'] ?? null)) {
                    sendFile("$dir/".$part['name'],$part['sha256'],'application/vnd.google-earth.kmz');
                }
            }
            reject('UNKNOWN_PART',404);
        case 'upload':
            [$png,$result] = resultFor($body,$project['survey']);
            unset($body);
            if ($project['result']!==null) {
                if (canonical($project['result'])!==canonical($result)) reject('CONTENT_CONFLICT',409);
                if (hash_file('sha256',"$dir/preview.png")!==$result['sha256']) {
                    reject('INTEGRITY_FAILURE',409);
                }
                emit($project);
            }
            atomicWrite("$dir/preview.png",$png);
            $project['state'] = 'review';
            $project['result'] = $result;
            break;
        case 'approve':
            if (!$project['result'] || ($body['sha256'] ?? null)!==$project['result']['sha256']) {
                reject('REVIEW_REQUIRED',409);
            }
            if (hash_file('sha256',"$dir/preview.png")!==$project['result']['sha256']) {
                reject('INTEGRITY_FAILURE',409);
            }
            if ($project['state']==='published') emit($project);
            $project['state'] = 'published';
            $project['approved_at'] = gmdate('c');
            break;
        case 'published':
            if ($project['state']!=='published') reject('NOT_PUBLISHED',403);
            // fall through
        case 'image':
            if (!$project['result']) reject('NO_IMAGE',404);
            sendFile("$dir/preview.png",$project['result']['sha256'],'image/png');
        }
    }
    saveProject($dir,$project);
    $summary['state'] = $project['state'];
    $catalog[$identity] = $summary;
    atomicWrite($catalogFile,json_encode($catalog,JSON_THROW_ON_ERROR));
    emit($project);
}

try {
    serve($dataDir);
} catch (\Throwable $e) {
    reject('INTERNAL_ERROR',500);
}
