<?php
declare(strict_types=1);

namespace SurveyPlanner;
require_once __DIR__.'/compare.php';

$dir = sys_get_temp_dir().'/survey-'.bin2hex(random_bytes(8));
$fixture = json_decode(file_get_contents(__DIR__.'/../contracts/survey.json'),true,64,JSON_THROW_ON_ERROR);
function reject(array $input): void
{
    global $dir;
    try {
        plan($input,$dir);
    } catch (\InvalidArgumentException $e) {
        return;
    }
    throw new \RuntimeException('Invalid survey accepted');
}

try {
    $p = plan($fixture,$dir);
    $first = $p['parts'][0];
    check(count($p['parts'])===1 && $first['waypoint_count']===342,'Unexpected captures');
    check($p['coverage']['samples']===2812 && $p['coverage']['missed']===0,'Coverage');
    check(!$p['flight_ready'] && $p['minimum_height_agl']===null && $p['slope']===null, 'Unknown terrain');
    check(plan($fixture,$dir)['parts']===$p['parts'],'Retry changed output');
    $zip = new \ZipArchive();
    check($zip->open($first['path'],\ZipArchive::RDONLY)===true && $zip->numFiles===2,'Preview ZIP');
    $manifest = json_decode(member($zip,'survey.json'),true,64,JSON_THROW_ON_ERROR);
    $zip->close();
    [$boundary,$hole] = $fixture['geometry']['coordinates'];
    foreach ($manifest['shots'] as $shot) {
        $point = $shot['position'];
        check(inside($boundary,$point) && !inside($hole,$point) && $shot['height_agl']===null,'Capture outside site');
    }
    foreach ($p['preview']['features'] as $feature) {
        if ($feature['properties']['kind']==='track' && $feature['geometry']['type']==='LineString') {
            $points = $feature['geometry']['coordinates'];
            for ($i=1; $i<count($hole); ++$i) {
                check(!intersects($points[0],end($points),$hole[$i-1],$hole[$i]),'Track crosses exclusion');
            }
        }
    }
    echo "PASS irregular survey, exclusion, coverage, missing terrain, archive and retry\n";

    $slope = $fixture;
    $slope['terrain'] = ['type'=>'plane','vertical_datum'=>'AHD','east_grade'=>0.02,'north_grade'=>0.05];
    $sloping = plan($slope,$dir);
    check($sloping['minimum_height_agl'] < 45 && $sloping['slope'] > 0.05, 'Sloping site');
    $split = plan($fixture+['max_waypoints'=>200],$dir);
    check(array_column($split['parts'],'waypoint_count')===[200,142] && $split['parts'][1]['part_id']==='P02','Waypoint split');
    $battery = plan($fixture+['battery_s'=>500],$dir);
    check(count($battery['parts'])>1 && max(array_column($battery['parts'],'estimated_seconds'))<=375,'Battery reserve');
    $gap = audit([[[0,0],[10,0],[10,10],[0,10],[0,0]]],[[0,0,5,10]],fn($x,$y)=>[$x,$y],0,10);
    check($gap['missed']===2 && count($gap['gaps'])===2,'Gap detection');
    echo "PASS slope, waypoint and battery splits, coverage gap\n";

    $slope['terrain']['north_grade'] = 0.35;
    reject($slope);
    $bad = $fixture;
    $bad['geometry']['coordinates'][0][2][0] = 181;
    reject($bad);
    $bad = $fixture;
    $bad['geometry']['coordinates'][0][1] = [147.001,-34.996];
    reject($bad);
    $bad = $fixture;
    $bad['capture']['action'] = 'unsupported';
    reject($bad);
    reject(array_replace($fixture,['altitude_reference'=>'absolute']));
    reject(array_replace($fixture,['altitude_m'=>-1]));
    reject(array_replace($fixture,['synthetic'=>false]));
    echo "PASS invalid coordinate, topology, action, altitude and synthetic guard\n";

    $native = "$dir/mock.kmz";
    $wpml = '<Document><executeHeightMode>relativeToStartPoint</executeHeightMode>';
    foreach ($manifest['shots'] as $shot) {
        $wpml .= '<Placemark><Point><coordinates>'.implode(',',$shot['position']).'</coordinates></Point>'.
                 '<executeHeight>60</executeHeight><actionActuatorFunc>takePhoto</actionActuatorFunc></Placemark>';
    }
    $wpml .= '</Document>';
    file_put_contents($native,kmz(['wpmz/waylines.wpml'=>$wpml],$dir));
    $report = compare($first['path'],$native);
    check($report['same_ordered_coordinates'] && $report['same_relative_heights'] &&
          $report['native_photo_actions']===342 && !$report['flight_ready'],'Mock comparison');
    file_put_contents($native,kmz(['wpmz/waylines.wpml'=>str_replace('>60<','>61<',$wpml)],$dir));
    check(!compare($first['path'],$native)['same_relative_heights'],'Height mismatch');
    echo "PASS synthetic WPML comparison and height mismatch (no native sample)\n";
} finally {
    foreach (glob("$dir/*") as $path) {
        unlink($path);
    }
    if (is_dir($dir)) {
        rmdir($dir);
    }
}
