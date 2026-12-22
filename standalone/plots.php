<?php
declare(strict_types=1);
namespace StandaloneSurvey;
require_once __DIR__.'/transit.php';

use function SurveyPlanner\{check, project, spans, intersects};

// Generate horizontal survey passes in local metres. Only connect adjacent passes
// when the whole joining segment stays inside this component and clears every ring.
function plotPasses(array $rings, callable $inverse, int $spacing, int &$budget): array
{
    $ys = array_column($rings[0],1);
    $low = min($ys);
    $height = max($ys)-$low;
    check($height>0, 'Empty plot.');
    $rows = max(1,(int)ceil($height/$spacing));
    $lines = [];
    $last = null;
    for ($row=0; $row<$rows; $row++) {
        $y = $low + ($row+0.5)*$height/$rows;
        foreach ($rings as $ring) {
            if (in_array($y,array_column($ring,1),true)) $y += min(1e-7,$height/100);
        }
        $runs = spans($rings,$y);
        foreach ($row%2 ? array_reverse($runs) : $runs as [$a,$b]) {
            if ($b <= $a) continue;
            check(--$budget>=0, 'Too many passes. Increase spacing or split the survey.');
            $margin = min(1.0,($b-$a)/10);
            $start = [$a+$margin,$y];
            $end = [$b-$margin,$y];
            if ($row%2) [$start,$end] = [$end,$start];
            $join = $last !== null;
            if ($join) {
                foreach ($rings as $ring) {
                    for ($i=1; $i<count($ring); $i++) {
                        if (intersects($last,$start,$ring[$i-1],$ring[$i])) {
                            $join = false;
                            break 2;
                        }
                    }
                }
            }
            if (!$join) $lines[] = [];
            $key = array_key_last($lines);
            $lines[$key][] = $inverse(...$start);
            $lines[$key][] = $inverse(...$end);
            $last = $end;
        }
    }
    check((bool)$lines, 'No valid pass inside polygon.');
    return $lines;
}

function plotPreview(array $body): array
{
    $map = 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}';
    check(($body['version']??null)===1 && ($body['basemap']??null)===$map, 'Unsupported BALMA map.');
    $spacing = $body['spacing']??12;
    check(is_int($spacing) && $spacing>=3 && $spacing<=100,'Choose spacing from 3 to 100 metres.');
    $plots = $body['plots']??null;
    check(is_array($plots) && array_is_list($plots) && count($plots)>0 && count($plots)<=100,'Expected 1–100 plots.');
    $result = [];
    $origin = null;
    $budget = 3000;
    $vertices = 0;
    foreach ($plots as $plot) {
        $number = $plot['number']??null;
        check(is_int($number) && $number>0 && $number<=999999,'Invalid plot number.');
        $name = $plot['classification']??'Vegetation';
        check(is_string($name) && strlen($name)<=400 && !preg_match('/[[:cntrl:]]/',$name),'Invalid classification.');
        $geometry = $plot['geometry']??[];
        $coords = $geometry['coordinates']??null;
        $parts = match ($geometry['type']??'') {
            'Polygon'=>[$coords], 'MultiPolygon'=>$coords, default=>null,
        };
        check(is_array($parts) && array_is_list($parts) && $parts, "Plot $number needs polygon geometry.");
        $routes = [];
        foreach ($parts as $part) {
            check(is_array($part) && is_array($part[0][0]??null), "Invalid polygon in plot $number.");
            foreach ($part as $ring) {
                check(is_array($ring),'Invalid polygon ring.');
                $vertices += count($ring);
            }
            check($vertices<=10000,'Over 10,000 vertices. Split the survey.');
            $origin ??= [$part[0][0][0]??null,$part[0][0][1]??null,0];
            try {
                [$rings,$inverse] = project(['takeoff'=>$origin,'geometry'=>['type'=>'Polygon','coordinates'=>$part]], 1536);
                array_push($routes,...plotPasses($rings,$inverse,$spacing,$budget));
            } catch (\InvalidArgumentException $e) {
                throw new \InvalidArgumentException("Plot $number • ".$e->getMessage());
            }
        }
        $result[] = ['number'=>$number,'classification'=>$name,'polygons'=>$parts,'routes'=>$routes];
    }
    $launch = $body['launch']??null;
    if ($launch!==null) {
        check(is_array($launch) && array_is_list($launch) && count($launch)===2,'Choose a launch point.');
        $lon = \SurveyPlanner\number($launch[0],-180,180);
        $lat = \SurveyPlanner\number($launch[1],-80,80);
        check(111320*hypot(($lon-$origin[0])*cos(deg2rad($lat)),$lat-$origin[1])<=2000,
              'Choose a launch point within 2 km of the survey.');
    }
    $planner = new TransitPlanner($result);
    $ordered = $planner->connect($result,$launch);
    if ($launch!==null) {
        foreach ($ordered as $i=>$plot) $ordered[$i] += $planner->homeLegs($plot,$launch);
    }
    return ['plots'=>$ordered,'launch'=>$launch,'basemap'=>$map,'spacing'=>$spacing,'flight_ready'=>false];
}
