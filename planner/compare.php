<?php
declare(strict_types=1);

namespace SurveyPlanner;

require_once __DIR__.'/plan.php';

function member(\ZipArchive $zip, string $name): string
{
    $meta = $zip->statName($name);
    check($meta && $meta['size'] <= 8*1024*1024, 'Missing or oversized member');
    $content = $zip->getFromName($name);
    check($content !== false && strlen($content) === $meta['size'], 'Member read failed');
    return $content;
}

function xmlQuery(string $content): \DOMXPath
{
    check(!str_contains($content, "\0") && stripos($content,'<!DOCTYPE') === false, 'Unexpected XML format');
    $doc = new \DOMDocument();
    check(@$doc->loadXML($content, LIBXML_NONET) && !$doc->doctype, 'Invalid XML');
    return new \DOMXPath($doc);
}

// Native content stays local. Return counts and booleans only, never XML or positions.
function compare(string $generated, string $native): array
{
    $zip = new \ZipArchive();
    check($zip->open($generated, \ZipArchive::RDONLY) === true, 'Cannot open generated archive');
    $survey = json_decode(member($zip,'survey.json'),true,64,JSON_THROW_ON_ERROR);
    $preview = xmlQuery(member($zip,'doc.kml'));
    $zip->close();
    check(($survey['synthetic'] ?? false) === true && ($survey['altitude_reference'] ?? '') === 'relative_to_takeoff',
          'Invalid generated reference');
    $alt = number($survey['altitude_m'] ?? null,10,120);
    $shots = $survey['shots'] ?? [];
    $points = $preview->query('//*[local-name()="Point"]/*[local-name()="coordinates"]');
    check($shots && count($shots) === $points->length, 'Preview count mismatch');
    foreach ($shots as $i=>$shot) {
        check($shot['action'] === 'photo', 'Unsupported action');
        [$lon,$lat] = $shot['position'];
        number($lon,-180,180);
        number($lat,-80,80);
        check($points[$i]->textContent === implode(',',[$lon,$lat]), 'Preview position mismatch');
    }
    check($zip->open($native, \ZipArchive::RDONLY) === true, 'Cannot open native archive');
    $query = xmlQuery(member($zip,'wpmz/waylines.wpml'));
    $zip->close();
    $reference = $query->query('//*[local-name()="executeHeightMode"]');
    $relative = $reference->length > 0;
    foreach ($reference as $node) {
        $relative = $relative && trim($node->textContent) === 'relativeToStartPoint';
    }
    $actions = $query->query('//*[local-name()="actionActuatorFunc"]');
    $photos = $other = 0;
    foreach ($actions as $node) {
        if (trim($node->textContent) === 'takePhoto') {
            ++$photos;
        } else {
            ++$other;
        }
    }
    $nativePoints = $query->query('//*[local-name()="Placemark"]');
    $positionsMatch = count($shots) === $nativePoints->length;
    $heightsMatch = $relative && $positionsMatch;
    foreach ($nativePoints as $i=>$node) {
        $coords = $query->query('./*[local-name()="Point"]/*[local-name()="coordinates"]',$node);
        $height = $query->query('./*[local-name()="executeHeight"]',$node);
        $parts = explode(',',trim($coords[0]->textContent ?? ''));
        check(count($parts)>=2 && is_numeric($parts[0]) && is_numeric($parts[1]),'Invalid native point');
        $lon = number((float)$parts[0], -180,180);
        $lat = number((float)$parts[1], -90,90);
        $positionsMatch = $positionsMatch && abs($shots[$i]['position'][0]-$lon)<1e-7
                                          && abs($shots[$i]['position'][1]-$lat)<1e-7;
        $heightsMatch = $heightsMatch && $height->length === 1 && is_numeric($height[0]->textContent)
                          && abs((float)$height[0]->textContent-$alt)<0.001;
    }
    return ['preview_points'=>count($shots), 'native_points'=>$nativePoints->length,
            'same_ordered_coordinates'=>$positionsMatch,'native_relative_to_start'=>$relative,
            'same_relative_heights'=>$heightsMatch,'native_photo_actions'=>$photos,
            'other_native_actions'=>$other,'flight_ready'=>false];
}

if (realpath($_SERVER['SCRIPT_FILENAME']) === __FILE__) {
    try {
        check($argc === 3, 'Usage: php planner/compare.php preview.kmz native.kmz');
        echo json_encode(compare($argv[1],$argv[2]), JSON_THROW_ON_ERROR)."\n";
    } catch (\Throwable $e) {
        fwrite(STDERR,"Cannot compare archives. Verify the input formats and file access.\n");
        exit(1);
    }
}
