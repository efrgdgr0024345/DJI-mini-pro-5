<?php
declare(strict_types=1);

namespace SurveyPlanner;
require_once __DIR__.'/geometry.php';

function feature(string $kind, string $type, array $coordinates, array $properties=[]): array
{
    return ['type'=>'Feature','properties'=>['kind'=>$kind]+$properties,
            'geometry'=>compact('type','coordinates')];
}

// Store with a fixed timestamp so a retry produces the same digest.
function kmz(array $entries, string $dir, int $compression=\ZipArchive::CM_STORE): string
{
    $path = tempnam($dir,'kmz');
    check($path !== false, 'Cannot stage KMZ');
    try {
        $zip = new \ZipArchive();
        check($zip->open($path, \ZipArchive::OVERWRITE) === true, 'Cannot open KMZ');
        foreach ($entries as $name=>$content) {
            check($zip->addFromString($name,$content)
                && $zip->setCompressionName($name, $compression)
                && $zip->setMtimeName($name, 946684800), 'Cannot create KMZ member');
        }
        check($zip->close(), 'Cannot finalise KMZ');
        return file_get_contents($path);
    } finally {
        unlink($path);
    }
}

function archive(array $survey, string $dir, string $id, array $shots, float $seconds): array
{
    $survey['part_id'] = $id;
    $survey['shots'] = $shots;
    $survey['artifacts'] = [];
    $kml = '<?xml version="1.0" encoding="UTF-8"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document>'.
        '<name>SIMULATION ONLY - NOT FOR FLIGHT</name>';
    foreach ($shots as $i=>$shot) {
        // Never reinterpret takeoff-relative heights as KML terrain-relative altitudes.
        $kml .= '<Placemark><name>Photo '.($i+1).'</name><description>'.
            $survey['altitude_m'].' m relative to takeoff</description><Point><coordinates>'.
            implode(',', $shot['position']).'</coordinates></Point></Placemark>';
    }
    $content = kmz(['doc.kml'=>$kml.'</Document></kml>', 'survey.json'=>json_encode($survey, JSON_THROW_ON_ERROR)], $dir);
    $sha = hash('sha256',$content);
    $name = "$id-$sha.kmz";
    $path = "$dir/$name";
    if (!file_exists($path)) {
        $file = fopen($path,'xb');
        check($file !== false && fwrite($file,$content) === strlen($content), 'Cannot write archive');
        fclose($file);
    }
    check(!is_link($path) && hash_file('sha256',$path) === $sha, 'Archive read-back failed');
    return ['part_id'=>$id, 'path'=>$path, 'name'=>$name, 'sha256'=>$sha, 'bytes'=>strlen($content),
            'waypoint_count'=>count($shots), 'estimated_seconds'=>ceil($seconds)];
}

function plan(array $s, string $dir): array
{
    foreach (['synthetic'=>true, 'version'=>1, 'crs'=>'EPSG:4326','units'=>'m','state'=>'planned',
              'vertical_datum'=>'AHD','altitude_reference'=>'relative_to_takeoff','part_id'=>'P01'] as $key=>$value) {
        check(($s[$key] ?? null) === $value, "Invalid $key");
    }
    foreach (['assessment_id','survey_id'] as $key) {
        check(is_string($s[$key] ?? null) && preg_match('/^[A-Za-z0-9_-]{1,80}$/D',$s[$key]), "Invalid $key");
    }
    check(is_int($s['revision'] ?? null) && $s['revision'] > 0, 'Invalid revision');
    $camera = $s['capture'] ?? [];
    check(is_array($camera) && !array_diff(array_keys($camera),['front_overlap','side_overlap','interval_s','action']) &&
          (!array_key_exists('action',$camera) || $camera['action'] === 'photo'), 'Only photo capture supported');
    check(!array_diff(array_keys($s), ['version','assessment_id','survey_id','revision','part_id','state','synthetic',
        'crs','units','geometry','takeoff','vertical_datum','altitude_reference','altitude_m','capture','terrain',
        'artifacts','battery_s','max_waypoints']), 'Unsupported survey field');
    $alt = number($s['altitude_m'] ?? null, 10,120);
    $interval = number($camera['interval_s'] ?? null, 1,30);
    $budget = 0.75 * number($s['battery_s'] ?? 1800, 120,3600);
    $limit = $s['max_waypoints'] ?? 500;
    check(is_int($limit) && $limit >= 1 && $limit <= 1000, 'Invalid part size');
    [$rings,$inverse] = project($s);
    $terrain = $s['terrain'] ?? null;
    $dx = $dy = 0;
    if ($terrain !== null) {
        check(($terrain['type'] ?? '') === 'plane' && ($terrain['vertical_datum'] ?? '') === 'AHD', 'Expected an AHD plane');
        $dx = number($terrain['east_grade'] ?? null,-1,1);
        $dy = number($terrain['north_grade'] ?? null,-1,1);
    }
    $height = fn($x,$y) => $alt-$dx*$x-$dy*$y;
    $min = min(array_map(fn($p) => $height(...$p), $rings[0]));
    check($min >= 5, 'Plane intersects or approaches capture altitude');
    $step = min(6*$interval,1.5*$min*(1-number($camera['front_overlap'] ?? null,0,0.95)));
    $spacing = $min*(1-number($camera['side_overlap'] ?? null,0,0.95));
    $bottom = min(array_column($rings[0],1));
    $top = max(array_column($rings[0],1));
    $rows = ceil(($top-$bottom)/$spacing);
    $features = $boxes = $parts = $shots = [];
    $elapsed = 45; // takeoff and landing allowance
    $prior = [0,0];
    $serial = 1;
    $id = 'P01';
    $return = 0;
    check(is_dir($dir) || mkdir($dir,0700,true), 'Cannot create output directory');
    $dir = realpath($dir);
    check($dir !== false, 'Invalid output path');
    for ($row=0; $row<$rows; ++$row) {
        $y = $bottom+($row+0.5)*($top-$bottom)/$rows;
        // Avoid a scan passing exactly along a horizontal exclusion edge.
        foreach ($rings as $ring) {
            if (in_array($y,array_column($ring,1),true)) {
                $y += 1e-7;
            }
        }
        $runs = spans($rings,$y);
        foreach ($row%2 ? array_reverse($runs) : $runs as [$left,$right]) {
            if ($right <= $left) {
                continue;
            }
            $count = ceil(($right-$left)/$step);
            $track = [];
            for ($i=0; $i<$count; ++$i) {
                check(count($boxes)<5000,'Too many simulated captures');
                $x = $left+(($row%2 ? $count-1-$i : $i)+0.5)*($right-$left)/$count;
                $pos = $inverse($x,$y);
                $home = hypot($x,$y)/6;
                $travel = max($interval,hypot($x-$prior[0],$y-$prior[1])/6);
                if (count($shots) >= $limit || $elapsed+$travel+$home > $budget) {
                    check((bool)$shots, 'Insufficient battery to reach capture');
                    if ($track) {
                        $features[] = trackFeature($track,$id);
                        $track = [];
                    }
                    $parts[] = archive($s,$dir,$id,$shots,$elapsed+$return);
                    $shots = [];
                    $id = sprintf('P%02d',++$serial);
                    $elapsed = 45;
                    $travel = max($interval,$home);
                    check($elapsed+$travel+$home <= $budget, 'Insufficient battery to reach capture');
                }
                $elapsed += $travel;
                $return = $home;
                $prior = [$x,$y];
                $track[] = $pos;
                $h = $height($x,$y);
                $box = [$x-0.75*$h,$y-0.5*$h,$x+0.75*$h,$y+0.5*$h];
                $boxes[] = $box;
                [$l,$b,$r,$t] = $box;
                $corners = [$inverse($l,$b),$inverse($r,$b),$inverse($r,$t),$inverse($l,$t),$inverse($l,$b)];
                $properties = ['part_id'=>$id,'height_agl'=>$terrain === null ? null : $h,'position'=>$pos];
                $features[] = feature('footprint','Polygon',[$corners],$properties);
                $shots[] = ['position'=>$pos,'action'=>'photo','height_agl'=>$properties['height_agl']];
            }
            $features[] = trackFeature($track,$id);
        }
    }
    check((bool)$shots, 'No valid capture positions');
    $parts[] = archive($s,$dir,$id,$shots,$elapsed+$return);
    $coverage = audit($rings,$boxes,$inverse,$bottom,$top);
    foreach ($coverage['gaps'] as $point) {
        $features[] = feature('gap','Point',$point);
    }
    return ['synthetic'=>true,'flight_ready'=>false,'altitude_reference'=>$s['altitude_reference'],'altitude_m'=>$alt,
            'minimum_height_agl'=>$terrain === null ? null : $min,'slope'=>$terrain === null ? null : hypot($dx,$dy),
            'coverage'=>$coverage, 'parts'=>$parts,'preview'=>['type'=>'FeatureCollection','features'=>$features]];
}

function trackFeature(array $track, string $id): array
{
    return count($track) === 1 ? feature('track','Point',$track[0],['part_id'=>$id])
                              : feature('track','LineString',$track,['part_id'=>$id]);
}

if (realpath($_SERVER['SCRIPT_FILENAME']) === __FILE__) {
    try {
        check($argc === 3, 'Usage: php planner/plan.php survey.json outputdir');
        $input = json_decode(file_get_contents($argv[1]),true,64,JSON_THROW_ON_ERROR);
        echo json_encode(plan($input,$argv[2]),JSON_THROW_ON_ERROR | JSON_UNESCAPED_SLASHES)."\n";
    } catch (\Throwable $e) {
        fwrite(STDERR,json_encode(['code'=>'PLAN_FAILED','message'=>$e->getMessage(),'retryable'=>false])."\n");
        exit(1);
    }
}
